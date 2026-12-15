"""Triage Queue — Gestor de Cola de Prioridad para Unidad de Urgencias.

Implementado exclusivamente con la biblioteca estándar de Python (`dataclasses`, `datetime`,
`heapq`, `typing`) sin dependencias externas.

Reglas de prioridad:
- Nivel 1 (crítico) siempre antes que Nivel 2 (urgente), y este antes que Nivel 3 (estándar).
- Dentro del mismo nivel de triaje, estricto orden de llegada (FIFO).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import heapq
import sys
from typing import Callable

TRIAGE_LABELS: dict[int, str] = {
    1: "Crítico",
    2: "Urgente",
    3: "Estándar",
}

VALID_TRIAGE_LEVELS: tuple[int, ...] = (1, 2, 3)


class EmptyQueueError(IndexError):
    """Se lanza al intentar extraer o consultar una cola de triaje vacía."""


@dataclass(frozen=True)
class Patient:
    """Representa un paciente registrado en la unidad de urgencias."""

    name: str
    triage_level: int
    arrived_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("El nombre del paciente no puede estar vacío.")
        object.__setattr__(self, "name", self.name.strip())

        if isinstance(self.triage_level, bool) or self.triage_level not in VALID_TRIAGE_LEVELS:
            raise ValueError(
                f"Nivel de triaje inválido ({self.triage_level!r}). "
                "Debe ser 1 (crítico), 2 (urgente) o 3 (estándar)."
            )

        if not isinstance(self.arrived_at, datetime):
            raise TypeError("arrived_at debe ser una instancia de datetime.")

        normalized_dt = (
            self.arrived_at.replace(tzinfo=timezone.utc)
            if self.arrived_at.tzinfo is None
            else self.arrived_at.astimezone(timezone.utc)
        )
        object.__setattr__(self, "arrived_at", normalized_dt)


class TriageQueue:
    """Cola de prioridad respaldada por un min-heap (`heapq`) con desempate FIFO.

    Cada entrada del heap almacena la tupla:
        (triage_level, arrived_at, sequence_number, patient)
    lo que garantiza O(log n) en inserción/extracción, O(1) en peek y estadísticas,
    y desempate FIFO determinista incluso cuando dos pacientes comparten timestamp.
    """

    def __init__(self) -> None:
        self._heap: list[tuple[int, datetime, int, Patient]] = []
        self._sequence: int = 0
        self._counts: dict[int, int] = {level: 0 for level in VALID_TRIAGE_LEVELS}

    def __len__(self) -> int:
        return len(self._heap)

    def is_empty(self) -> bool:
        """Indica si la cola no tiene pacientes en espera."""
        return len(self._heap) == 0

    def enqueue(self, patient: Patient) -> None:
        """Añade un paciente respetando nivel de triaje (1 < 2 < 3) y orden de llegada."""
        if not isinstance(patient, Patient):
            raise TypeError("Solo se pueden encolar instancias de Patient.")
        entry = (patient.triage_level, patient.arrived_at, self._sequence, patient)
        self._sequence += 1
        heapq.heappush(self._heap, entry)
        self._counts[patient.triage_level] += 1

    def dequeue(self) -> Patient:
        """Extrae y devuelve el siguiente paciente a atender; lanza EmptyQueueError si está vacía."""
        if not self._heap:
            raise EmptyQueueError(
                "La cola de triaje está vacía; no hay pacientes para llamar."
            )
        _, _, _, patient = heapq.heappop(self._heap)
        self._counts[patient.triage_level] -= 1
        return patient

    def peek(self) -> Patient:
        """Devuelve el siguiente paciente a atender sin retirarlo de la cola."""
        if not self._heap:
            raise EmptyQueueError(
                "La cola de triaje está vacía; no hay ningún paciente siguiente."
            )
        return self._heap[0][3]

    def list_queue(self) -> list[Patient]:
        """Devuelve todos los pacientes en espera ordenados exactamente según su turno de atención."""
        return [entry[3] for entry in sorted(self._heap)]

    def stats(self) -> dict[int, int]:
        """Devuelve un diccionario con el número de pacientes en espera por nivel de triaje."""
        return dict(self._counts)


class TriageCLI:
    """Interfaz de línea de comandos para operar la cola de triaje sin acoplar lógica de negocio."""

    def __init__(
        self,
        queue: TriageQueue,
        input_fn: Callable[[str], str] = input,
        output_fn: Callable[[str], None] = print,
    ) -> None:
        self.queue = queue
        self._input = input_fn
        self._output = output_fn

    def _print_menu(self) -> None:
        self._output("\n=== Gestor de Cola de Triaje — Urgencias ===")
        self._output("1. Añadir nuevo paciente")
        self._output("2. Llamar al siguiente paciente")
        self._output("3. Ver quién es el siguiente paciente (peek)")
        self._output("4. Ver la cola actual")
        self._output("5. Ver estadísticas de la cola")
        self._output("6. Salir")

    def _handle_add_patient(self) -> None:
        while True:
            name = self._input("Nombre del paciente: ").strip()
            if name:
                break
            self._output("Error: el nombre del paciente no puede estar vacío.")

        while True:
            raw_level = self._input(
                "Nivel de triaje (1 = crítico, 2 = urgente, 3 = estándar): "
            ).strip()
            try:
                level = int(raw_level)
                patient = Patient(name=name, triage_level=level)
                break
            except ValueError as exc:
                self._output(f"Entrada inválida: {exc}")

        self.queue.enqueue(patient)
        label = TRIAGE_LABELS[patient.triage_level]
        self._output(
            f"Paciente registrado: {patient.name} | Nivel {patient.triage_level} ({label}) "
            f"| Llegada: {patient.arrived_at.strftime('%H:%M:%S UTC')}"
        )

    def _handle_call_next(self) -> None:
        try:
            patient = self.queue.dequeue()
        except EmptyQueueError as exc:
            self._output(str(exc))
            return
        label = TRIAGE_LABELS[patient.triage_level]
        self._output(
            f"Llamando a: {patient.name} | Nivel {patient.triage_level} ({label}) "
            f"| Llegada: {patient.arrived_at.strftime('%H:%M:%S UTC')}"
        )

    def _handle_peek(self) -> None:
        try:
            patient = self.queue.peek()
        except EmptyQueueError as exc:
            self._output(str(exc))
            return
        label = TRIAGE_LABELS[patient.triage_level]
        self._output(
            f"Siguiente en espera: {patient.name} | Nivel {patient.triage_level} ({label}) "
            f"| Llegada: {patient.arrived_at.strftime('%H:%M:%S UTC')}"
        )

    def _handle_list_queue(self) -> None:
        waiting = self.queue.list_queue()
        if not waiting:
            self._output("No hay pacientes en espera en este momento.")
            return
        self._output("\nPacientes en espera (en orden de atención):")
        for idx, patient in enumerate(waiting, start=1):
            label = TRIAGE_LABELS[patient.triage_level]
            self._output(
                f"  {idx}. {patient.name} — Nivel {patient.triage_level} ({label}) "
                f"— Llegada: {patient.arrived_at.strftime('%H:%M:%S UTC')}"
            )

    def _handle_stats(self) -> None:
        counts = self.queue.stats()
        total = sum(counts.values())
        self._output("\nEstadísticas de espera por nivel de triaje:")
        for level in VALID_TRIAGE_LEVELS:
            self._output(f"  Nivel {level} ({TRIAGE_LABELS[level]}): {counts[level]}")
        self._output(f"  Total en espera: {total}")

    def run(self) -> None:
        """Ejecuta el bucle interactivo principal del menú CLI."""
        while True:
            self._print_menu()
            try:
                choice = self._input("Selecciona una opción (1-6): ").strip()
            except (EOFError, KeyboardInterrupt):
                self._output("\nSaliendo del gestor de triaje.")
                break

            if choice == "1":
                self._handle_add_patient()
            elif choice == "2":
                self._handle_call_next()
            elif choice == "3":
                self._handle_peek()
            elif choice == "4":
                self._handle_list_queue()
            elif choice == "5":
                self._handle_stats()
            elif choice == "6":
                self._output("Cerrando gestor de cola de triaje. ¡Hasta luego!")
                break
            else:
                self._output(
                    "Opción no válida. Por favor ingresa un número entre 1 y 6."
                )


def main() -> int:
    """Punto de entrada de la aplicación de terminal."""
    cli = TriageCLI(TriageQueue())
    cli.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
