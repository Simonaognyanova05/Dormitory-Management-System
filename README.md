# Dormitory Management System

## OCR microservice

The OCR microservice lives in [`ocr-service/`](ocr-service/) and runs as an independent Node.js/Express process. The FastAPI monolith calls it over HTTP through `POST /api/v1/ocr/process`.

- [Install and start the OCR service](ocr-service/README.md#run-locally). Run the setup, start, and test commands from `ocr-service/`.
- [Connect the FastAPI monolith](ocr-service/README.md#connect-the-fastapi-monolith).
- [API contract](ocr-service/OCR_API_CONTRACT.md) and [Postman demo](ocr-service/DEMO.md).

## Project documentation

- [Software requirements](<Спецификация на софтуерните изисквания.docx>)
- [Architecture](<Архитектурен проект.docx>)
