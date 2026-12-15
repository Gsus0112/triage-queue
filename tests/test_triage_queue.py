"""Pruebas unitarias para Triage Queue (solo biblioteca estándar: unittest)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import unittest

from triage_queue import EmptyQueueError, Patient, TriageCLI, TriageQueue


class TestTriageQueue(unittest.TestCase):
    """Verifica prioridad, FIFO, operaciones requeridas, casos borde y CLI."""

    def test_priority_order_critical_preempts_urgent_and_standard(self) -> None:
        queue = TriageQueue()
        t0 = datetime(2026, 12, 14, 10, 0, 0, tzinfo=timezone.utc)

        p_std = Patient("Carlos", 3, arrived_at=t0)
        p_urg = Patient("Lucía", 2, arrived_at=t0 + timedelta(seconds=10))
        p_crit = Patient("Marta", 1, arrived_at=t0 + timedelta(seconds=20))

        queue.enqueue(p_std)
        queue.enqueue(p_urg)
        # Paciente crítico llega después de nivel 2 y 3, pero debe salir primero
        queue.enqueue(p_crit)

        self.assertEqual(queue.peek(), p_crit)
        self.assertEqual(
            [p.name for p in queue.list_queue()],
            ["Marta", "Lucía", "Carlos"],
        )
        self.assertEqual(queue.dequeue(), p_crit)
        self.assertEqual(queue.dequeue(), p_urg)
        self.assertEqual(queue.dequeue(), p_std)

    def test_strict_fifo_within_same_triage_level_even_with_identical_timestamps(
        self,
    ) -> None:
        queue = TriageQueue()
        same_ts = datetime(2026, 12, 14, 12, 0, 0, tzinfo=timezone.utc)

        p1 = Patient("Primero", 2, arrived_at=same_ts)
        p2 = Patient("Segundo", 2, arrived_at=same_ts)
        p3 = Patient("Tercero", 2, arrived_at=same_ts)

        queue.enqueue(p1)
        queue.enqueue(p2)
        queue.enqueue(p3)

        self.assertEqual(
            [p.name for p in queue.list_queue()],
            ["Primero", "Segundo", "Tercero"],
        )
        self.assertEqual(queue.dequeue().name, "Primero")
        self.assertEqual(queue.dequeue().name, "Segundo")
        self.assertEqual(queue.dequeue().name, "Tercero")

    def test_stats_tracks_waiting_counts_by_triage_level(self) -> None:
        queue = TriageQueue()
        self.assertEqual(queue.stats(), {1: 0, 2: 0, 3: 0})

        queue.enqueue(Patient("P1", 1))
        queue.enqueue(Patient("P2", 1))
        queue.enqueue(Patient("P3", 3))
        self.assertEqual(queue.stats(), {1: 2, 2: 0, 3: 1})

        queue.dequeue()
        self.assertEqual(queue.stats(), {1: 1, 2: 0, 3: 1})

    def test_empty_queue_operations_and_validation_edge_cases(self) -> None:
        queue = TriageQueue()
        with self.assertRaises(EmptyQueueError):
            queue.dequeue()
        with self.assertRaises(EmptyQueueError):
            queue.peek()

        with self.assertRaises(ValueError):
            Patient("   ", 1)
        with self.assertRaises(ValueError):
            Patient("Ana", 0)
        with self.assertRaises(ValueError):
            Patient("Ana", 4)
        with self.assertRaises(ValueError):
            Patient("Ana", True)  # type: ignore[arg-type]

    def test_cli_handles_invalid_inputs_empty_queue_and_happy_path(self) -> None:
        inputs = iter(
            [
                "9",          # opción menú inválida
                "2",          # dequeue en cola vacía -> mensaje descriptivo, no rompe
                "3",          # peek en cola vacía -> mensaje descriptivo, no rompe
                "1",          # añadir paciente
                "",           # nombre vacío -> vuelve a pedir
                "Elena",      # nombre válido
                "abc",        # nivel inválido -> vuelve a pedir
                "5",          # nivel fuera de rango -> vuelve a pedir
                "2",          # nivel válido (urgente)
                "1",          # añadir otro paciente
                "Mateo",
                "1",          # nivel crítico
                "4",          # listar cola (Mateo antes que Elena)
                "5",          # estadísticas
                "2",          # llamar a Mateo
                "3",          # peek -> Elena
                "6",          # salir
            ]
        )
        outputs: list[str] = []
        cli = TriageCLI(
            TriageQueue(),
            input_fn=lambda _prompt: next(inputs),
            output_fn=outputs.append,
        )
        cli.run()

        full_output = "\n".join(outputs)
        self.assertIn("Opción no válida", full_output)
        self.assertIn("cola de triaje está vacía", full_output)
        self.assertIn("Llamando a: Mateo | Nivel 1 (Crítico)", full_output)
        self.assertIn("Siguiente en espera: Elena | Nivel 2 (Urgente)", full_output)
        self.assertIn("Nivel 1 (Crítico): 1", full_output)


if __name__ == "__main__":
    unittest.main()
