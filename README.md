# Triage Queue — Gestor de Cola de Prioridad (Urgencias)

Programa CLI en Python puro (solo biblioteca estándar) que modela la cola de triaje de una unidad de urgencias hospitalaria usando un min-heap (`heapq`) con desempate estricto FIFO por orden de llegada.

## Requisitos
- Python 3.11+ (sin paquetes externos; solo biblioteca estándar: `dataclasses`, `datetime`, `heapq`).

## Ejecución
```bash
python triage_queue.py
```

## Pruebas unitarias
```bash
python -m unittest discover -s tests -v
```

## Estructura
- `triage_queue.py`: clases `Patient`, `TriageQueue`, `EmptyQueueError`, `TriageCLI` y punto de entrada `main()`.
- `DESIGN.md`: justificación de `heapq` frente a alternativas y análisis de concurrencia entre workers.
- `tests/test_triage_queue.py`: pruebas unitarias de prioridad, FIFO, casos borde y CLI.
