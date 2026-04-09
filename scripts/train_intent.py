#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Train PhoBERT intent classifier.

Input format (CSV or JSONL/JSON):
- text_column: question/text
- label_column: intent label string

Example CSV:
text,label
Quang h?p là g??,definition
V? sao có mýa?,cause
So sánh mýa và sýõng,compare

Notes:
- PhoBERT works best with Vietnamese word segmentation.
- This script tries to segment text before tokenization if VnCoreNLP/py_vncorenlp is available.
"""

import argparse
import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from datasets import DatasetDict, load_dataset
from sklearn.metrics import accuracy_score, f1_score
from transformers import (
    AutoModelForSequenceClassification,
    AutoTokenizer,
    DataCollatorWithPadding,
    Trainer,
    TrainingArguments,
    set_seed,
)

logger = logging.getLogger(__name__)


class VietnameseWordSegmenter:
    """
    Optional Vietnamese word segmenter wrapper.
    Uses py_vncorenlp if available; otherwise falls back to raw text.
    """

    def __init__(
        self,
        vncorenlp_dir: Optional[str] = None,
        download_if_missing: bool = False,
    ):
        self.available = False
        self.annotator = None

        try:
            import py_vncorenlp  # type: ignore

            if vncorenlp_dir:
                if download_if_missing and not os.path.exists(vncorenlp_dir):
                    logger.info("Downloading VnCoreNLP model to %s", vncorenlp_dir)
                    py_vncorenlp.download_model(save_dir=vncorenlp_dir)

                if os.path.exists(vncorenlp_dir):
                    self.annotator = py_vncorenlp.VnCoreNLP(
                        annotators=["wseg"],
                        save_dir=vncorenlp_dir,
                    )
                    self.available = True
                    logger.info("VnCoreNLP segmenter loaded from %s", vncorenlp_dir)
                else:
                    logger.warning(
                        "vncorenlp_dir does not exist: %s. Falling back to raw text.",
                        vncorenlp_dir,
                    )
            else:
                logger.warning("vncorenlp_dir not provided. Falling back to raw text.")
        except Exception as exc:
            logger.warning("Could not initialize VnCoreNLP segmenter: %s", exc)

    @staticmethod
    def _flatten_output(output: Any) -> str:
        if output is None:
            return ""
        if isinstance(output, str):
            return output
        if isinstance(output, list):
            tokens: List[str] = []
            for item in output:
                if isinstance(item, list):
                    tokens.extend(str(x) for x in item)
                else:
                    tokens.append(str(item))
            return " ".join(tokens)
        return str(output)

    def segment(self, text: str) -> str:
        if not self.available or self.annotator is None:
            return text

        try:
            segmented = self.annotator.word_segment(text)
            return self._flatten_output(segmented)
        except Exception as exc:
            logger.warning("Segmentation failed, fallback to raw text: %s", exc)
            return text


def infer_data_format(path: str) -> str:
    suffix = Path(path).suffix.lower()
    if suffix in {".csv", ".tsv"}:
        return "csv"
    if suffix in {".json", ".jsonl"}:
        return "json"
    raise ValueError(f"Unsupported file format: {suffix}. Use CSV, JSON, or JSONL.")


def load_data_files(train_file: str, validation_file: Optional[str]) -> DatasetDict:
    data_format = infer_data_format(train_file)

    if validation_file:
        validation_format = infer_data_format(validation_file)
        if validation_format != data_format:
            raise ValueError("train_file and validation_file must use the same format.")
        raw = load_dataset(
            data_format,
            data_files={"train": train_file, "validation": validation_file},
        )
        return DatasetDict({"train": raw["train"], "validation": raw["validation"]})

    raw = load_dataset(data_format, data_files={"train": train_file})
    split = raw["train"].train_test_split(test_size=0.1, seed=42)
    return DatasetDict({"train": split["train"], "validation": split["test"]})


def main() -> None:
    parser = argparse.ArgumentParser(description="Fine-tune PhoBERT for intent classification.")
    parser.add_argument("--train_file", type=str, required=True, help="Path to CSV/JSONL training file.")
    parser.add_argument("--validation_file", type=str, default=None, help="Optional validation file.")
    parser.add_argument("--text_column", type=str, default="text", help="Text column name.")
    parser.add_argument("--label_column", type=str, default="label", help="Label column name.")
    parser.add_argument("--model_name_or_path", type=str, default="vinai/phobert-base-v2")
    parser.add_argument("--output_dir", type=str, default="./phobert_intent_model")
    parser.add_argument("--vncorenlp_dir", type=str, default=None, help="Path to VnCoreNLP model directory.")
    parser.add_argument("--download_segmenter", action="store_true", help="Download VnCoreNLP if missing.")
    parser.add_argument("--max_length", type=int, default=256)
    parser.add_argument("--num_train_epochs", type=float, default=3.0)
    parser.add_argument("--learning_rate", type=float, default=2e-5)
    parser.add_argument("--train_batch_size", type=int, default=16)
    parser.add_argument("--eval_batch_size", type=int, default=16)
    parser.add_argument("--weight_decay", type=float, default=0.01)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)
    set_seed(args.seed)

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    segmenter = VietnameseWordSegmenter(
        vncorenlp_dir=args.vncorenlp_dir,
        download_if_missing=args.download_segmenter,
    )

    datasets = load_data_files(args.train_file, args.validation_file)

    if args.text_column not in datasets["train"].column_names:
        raise ValueError(f"Missing text column '{args.text_column}' in dataset.")
    if args.label_column not in datasets["train"].column_names:
        raise ValueError(f"Missing label column '{args.label_column}' in dataset.")

    all_labels = set(str(x) for x in datasets["train"][args.label_column])
    all_labels.update(str(x) for x in datasets["validation"][args.label_column])
    label_list = sorted(all_labels)
    label2id = {label: idx for idx, label in enumerate(label_list)}
    id2label = {idx: label for label, idx in label2id.items()}

    tokenizer = AutoTokenizer.from_pretrained(args.model_name_or_path)

    def preprocess_batch(batch: Dict[str, List[Any]]) -> Dict[str, Any]:
        texts = [segmenter.segment(str(text)) for text in batch[args.text_column]]
        tokenized = tokenizer(
            texts,
            truncation=True,
            max_length=args.max_length,
        )
        tokenized["labels"] = [label2id[str(lbl)] for lbl in batch[args.label_column]]
        return tokenized

    remove_columns = list(datasets["train"].column_names)
    tokenized = datasets.map(
        preprocess_batch,
        batched=True,
        remove_columns=remove_columns,
        desc="Tokenizing and segmenting",
    )

    model = AutoModelForSequenceClassification.from_pretrained(
        args.model_name_or_path,
        num_labels=len(label_list),
        id2label=id2label,
        label2id=label2id,
    )

    data_collator = DataCollatorWithPadding(tokenizer=tokenizer)

    def compute_metrics(eval_pred: Tuple[np.ndarray, np.ndarray]) -> Dict[str, float]:
        logits, labels = eval_pred
        preds = np.argmax(logits, axis=-1)
        return {
            "accuracy": float(accuracy_score(labels, preds)),
            "macro_f1": float(f1_score(labels, preds, average="macro")),
        }

    training_args = TrainingArguments(
        output_dir=str(output_dir),
        learning_rate=args.learning_rate,
        per_device_train_batch_size=args.train_batch_size,
        per_device_eval_batch_size=args.eval_batch_size,
        num_train_epochs=args.num_train_epochs,
        weight_decay=args.weight_decay,
        eval_strategy="epoch",
        save_strategy="epoch",
        load_best_model_at_end=True,
        metric_for_best_model="macro_f1",
        greater_is_better=True,
        logging_steps=25,
        save_total_limit=2,
        report_to="none",
        seed=args.seed,
    )

    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=tokenized["train"],
        eval_dataset=tokenized["validation"],
        processing_class=tokenizer,
        data_collator=data_collator,
        compute_metrics=compute_metrics,
    )

    trainer.train()

    trainer.save_model(str(output_dir))
    tokenizer.save_pretrained(str(output_dir))

    with open(output_dir / "label2id.json", "w", encoding="utf-8") as f:
        json.dump(label2id, f, ensure_ascii=False, indent=2)
    with open(output_dir / "id2label.json", "w", encoding="utf-8") as f:
        json.dump(id2label, f, ensure_ascii=False, indent=2)

    print(f"Saved model to: {output_dir}")
    print(f"Labels: {label_list}")


if __name__ == "__main__":
    main()
