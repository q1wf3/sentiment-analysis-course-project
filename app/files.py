"""Decode CSV input and create reports for spreadsheet import."""

import csv
import io

from pydantic import ValidationError

from app.schemas import LABELS, MAX_ROWS, MAX_TEXT, RunResult, TextInput


def read_csv(payload: bytes) -> list[str]:
    try:
        text = payload.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError("Сохраните CSV в кодировке UTF-8.") from error
    if "\0" in text:
        raise ValueError("CSV содержит недопустимый нулевой символ.")

    candidates = []
    for delimiter in (",", ";"):
        records = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
        try:
            first_row = next((row for row in records if any(cell.strip() for cell in row)), [])
            headers = [cell.strip().casefold() for cell in first_row]
        except csv.Error:
            continue
        if headers.count("text") == 1:
            candidates.append((headers, records))
    if not candidates:
        raise ValueError("В заголовке CSV нужна ровно одна колонка text.")
    headers, records = max(candidates, key=lambda item: len(item[0]))
    try:
        index = headers.index("text")
        texts = []
        for number, row in enumerate(records, 2):
            if not row:
                continue
            if len(row) != len(headers):
                raise ValueError(f"Запись {number}: число полей не совпадает с заголовком.")
            if len(texts) >= MAX_ROWS:
                raise ValueError(f"CSV может содержать до {MAX_ROWS} текстов.")
            try:
                texts.append(TextInput(text=row[index]).text)
            except ValidationError as error:
                raise ValueError(
                    f"Запись {number}: длина текста должна быть от 1 до {MAX_TEXT}."
                ) from error
    except csv.Error as error:
        raise ValueError("Не удалось прочитать CSV. Проверьте разделители и кавычки.") from error
    if not texts:
        raise ValueError("Добавьте в CSV хотя бы один текст.")
    return texts


def spreadsheet_text(text: str) -> str:
    if text.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")) or text.startswith(
        ("\t", "\r", "\n")
    ):
        return "'" + text
    return text


def export_csv(run: RunResult) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, delimiter=";")
    writer.writerow(["position", "text", "label", *LABELS])
    for prediction in run.predictions:
        writer.writerow(
            [
                prediction.position,
                spreadsheet_text(prediction.text),
                prediction.label,
                *(f"{prediction.scores[label]:.6f}" for label in LABELS),
            ]
        )
    return stream.getvalue().encode("utf-8-sig")
