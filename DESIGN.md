# Notas de Diseño — Triage Queue

## 1. Elección de la estructura de datos interna (`heapq`) frente a alternativas

En `TriageQueue` se eligió un **min-heap binario (`heapq`)** almacenando tuplas de la forma:

```python
(patient.triage_level, patient.arrived_at, sequence_number, patient)
```

### Comparación frente a las alternativas

| Estructura | `enqueue` | `dequeue` | `peek` | `stats` | Ventajas y desventajas para urgencias |
|---|---|---|---|---|---|
| **Min-heap (`heapq`)** *(elegida)* | $O(\log n)$ | $O(\log n)$ | $O(1)$ | $O(1)$ *(con contador)* | Inserta un paciente de nivel 1 al frente relativo sin reordenar toda la cola; escala de forma natural si mañana el hospital adopta 5 niveles ESI o puntajes compuestos. |
| **Una sola `deque`** | $O(1)$ o $O(n)$ | $O(1)$ | $O(1)$ | $O(n)$ | Solo soporta FIFO puro por extremos (`append`/`appendleft`). Si llega un nivel 1 mientras hay nivel 2 y 3 esperando, no puede ubicarse entre nivel 1 existente y nivel 2 sin recorrer o reconstruir la cola ($O(n)$). |
| **Lista ordenada (`list`)** | $O(n)$ | $O(1)$ o $O(n)$ | $O(1)$ | $O(n)$ | Mantener orden requiere desplazar elementos en memoria en cada inserción de alta prioridad (`insert(i, x)` es $O(n)$) o reordenar toda la lista ($O(n \log n)$). |
| **Tres `deque` separadas** | $O(1)$ | $O(1)$ | $O(1)$ | $O(1)$ | Muy rápida para exactamente 3 niveles fijos, pero rígida ante cambios de reglas clínicas (ej. añadir sub-niveles de prioridad o envejecimiento por tiempo de espera). |

### Por qué la tupla incluye `(triage_level, arrived_at, sequence_number)`
- `triage_level` primero garantiza que todo nivel `1` preceda a `2`, y todo `2` preceda a `3`.
- `arrived_at` en UTC asegura orden cronológico dentro del mismo nivel.
- `sequence_number` (entero monotónico creciente) desempata de forma determinista en estricto orden FIFO si dos pacientes se registran en el mismo microsegundo, evitando además que Python intente comparar instancias de `Patient` directamente.

---

## 2. Manejo de mutación concurrente entre workers

**Escenario:** Un worker *A* intenta extraer el siguiente paciente de la cola (`dequeue`) exactamente en el mismo instante en que un worker *B* encola un nuevo paciente crítico de nivel 1 (`enqueue`).

### Riesgo si no se controla el orden de mutación
- En memoria: dos hilos modificando un heap sin exclusión mutua pueden corromper la propiedad de heap o desincronizar el diccionario `_counts`, provocando pérdidas o **doble atención** del mismo paciente.
- En un sistema distribuido con base de datos: si el worker *A* lee primero (`SELECT` / `peek`) y marca al paciente como atendido después de empezar a procesarlo, otro worker puede leer la misma fila antes del `UPDATE`, o el paciente recién encolado puede provocar lecturas sucias.

### Estrategia y orden exacto de mutación para evitar el doble procesamiento

1. **En memoria (proceso multihilo):**
   - Toda operación que lea o mute el heap y los contadores (`enqueue`, `dequeue`, `peek`, `list_queue`, `stats`) debe ejecutarse bajo un `threading.Lock` para serializar las transiciones de la estructura de datos.

2. **En producción distribuida (múltiples workers sobre base de datos):**
   - **Orden estricto de mutación:**
     1. **Inserción (Worker B — encolar paciente crítico):** ejecuta `INSERT INTO triage_queue (..., status) VALUES (..., 'waiting')` dentro de una transacción atómica. Hasta que hace `COMMIT`, el paciente no es visible a medio construir; una vez confirmado, queda disponible inmediatamente para el siguiente ciclo de extracción.
     2. **Reclamación atómica antes de procesar (Worker A — extraer):** el worker **primero** cambia el estado en base de datos en una única operación atómica **antes** de mostrar el nombre en pantalla o iniciar cualquier efecto secundario:
        ```sql
        WITH next_patient AS (
            SELECT id
            FROM triage_queue
            WHERE status = 'waiting'
            ORDER BY triage_level ASC, arrived_at ASC, id ASC
            FOR UPDATE SKIP LOCKED
            LIMIT 1
        )
        UPDATE triage_queue
        SET status = 'attending',
            claimed_by = :worker_id,
            claimed_at = now()
        FROM next_patient
        WHERE triage_queue.id = next_patient.id
        RETURNING triage_queue.*;
        ```
     3. **Atención y cierre (`attending` → `completed` / reencolado):** solo el worker que ganó el `UPDATE` (1 fila retornada) atiende al paciente. Si el worker cae a mitad de la atención, un monitor por timeout puede detectar registros bloqueados en `attending` demasiado tiempo y recuperarlos de forma explícita.

De este modo, la transición de estado (`waiting` → `attending`) **precede siempre** al procesamiento y actúa como lock atómico, impidiendo el doble procesamiento aunque llegue un paciente crítico en el mismo milisegundo.
