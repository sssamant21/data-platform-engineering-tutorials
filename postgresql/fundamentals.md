# Chapter 000 — PostgreSQL fundamentals and use cases

[Course index](README.md) · [Module guide](MASTER-PLAN.md) · [Next chapter](chapters/001-postgresql-responsibilities-for-dbre-and-sre.md)

**Start here if you are new to databases.** Allow 20 minutes to read and another 10 minutes for the optional exercise. You can follow the worked example without installing software or knowing SQL.

A clinic has one opening at 9 a.m. Two receptionists see it on their screens. Both click **Book** before either screen refreshes. What stops the clinic from promising the same appointment to two people?

The answer begins with a rule that every booking must follow, even when several people are working at once. We will put that rule in PostgreSQL and see what happens when a second booking arrives.

## 1. What is PostgreSQL?

A **database** is an organized collection of information. A **database management system** is the software that stores that information, answers questions about it and controls who can change it.

**PostgreSQL**, often called **Postgres**, is an open-source relational database management system. Relational means that we organize facts in tables and can connect related facts using shared values. **SQL** is the language we use to ask questions and make changes. PostgreSQL understands SQL. Other database systems understand SQL too, with some differences.

Think of a spreadsheet listing appointments. Each row describes one appointment. A spreadsheet is convenient for a small list. As the clinic adds an online portal and a call center, every way of booking must follow the same rules. A database server gives these applications a shared place to enforce them.

## 2. PostgreSQL architecture and the application

1. A receptionist selects a time in the clinic application.
2. The application connects to the PostgreSQL **server** using a login with permission to book appointments. Software that talks to a server is called a **client**. The command-line tool `psql` is another client.
3. The application sends a SQL request. PostgreSQL checks permissions and data rules, then returns a result or an error.
4. The application waits for the database to confirm that the change was saved before displaying a confirmation.

A PostgreSQL server can manage several databases. A connection selects one database. Inside it, **schemas** group related objects, much like folders group files. In the name `clinic.bookings`, `clinic` is the schema and `bookings` is the table. A **role** is a named identity that can own objects or receive permissions. Some roles can log in.

### PostgreSQL architecture — Follow one booking

**Architecture** describes the parts of a system and how they work together. Imagine the receptionist clicks **Book** for slot 101. The clinic application sends a request to save a new booking. Where does that information go, and what survives if the server loses power?

![The clinic application exchanges SQL and results with a PostgreSQL backend. Shared buffers hold data pages and WAL buffers hold change records. Each has its own files on storage.](diagrams/booking-architecture.svg)

[Open the full-size architecture diagram](diagrams/booking-architecture.svg)

Read the diagram from the top. The two columns show different kinds of information. The example assumes a regular, logged table on one PostgreSQL server using the default durability settings.

1. **Client and connection.** The clinic application is the client. PostgreSQL starts a server process called a **backend** for each database connection. An application can reuse an existing connection for many bookings.
2. **Query processing.** The backend checks the SQL, plans how to do the work and executes it. For this booking, PostgreSQL must check whether someone has already claimed the slot.
3. **Shared memory.** PostgreSQL works with small blocks of data called **pages**. It keeps frequently used table and index pages in a memory area called **shared buffers**. If a needed page is missing, PostgreSQL reads it from storage. Inserting the booking changes pages in memory.
4. **Write-ahead log (WAL).** PostgreSQL also records changes in a recovery log. WAL buffers temporarily hold these records in memory. Before PostgreSQL writes a changed data page to its file, it must first make the corresponding log records durable on storage.
5. **Commit and reply.** A commit makes the booking final. With the default settings on this single server, PostgreSQL waits for the log through the commit record to reach durable storage before confirming success. It can reply while some changed pages are still only in memory.

**Why keep both data files and a log?** Imagine a power failure just after the receptionist sees “Booking confirmed.” The latest booking may still be missing from the data files. When PostgreSQL restarts, it uses the log to replay changes needed to recover the database. This depends on working storage that honors write requests. Losing the entire disk is a different failure and requires a separate recovery plan.

### What happens in the background?

| Component | Job | Why it matters to the clinic |
|---|---|---|
| Background writer | Writes some changed pages to data files over time | Can reduce the writing work a booking request has to do itself |
| Checkpointer | Coordinates writing and synchronizing data at checkpoints | Gives recovery a place to start so it can skip older changes |
| Autovacuum workers | Reclaim space from obsolete row versions when safe and refresh statistics as needed | Help frequently updated tables reuse space and give the planner better information |

This picture covers one server. A **standby** is another PostgreSQL instance that can replay changes from the primary server. A standby can help restore service after a server failure. An accidental deletion can reach the standby too, which is one reason to keep tested backups.

For a closer look at processes, memory and recovery, see [Chapter 002 — PostgreSQL architecture](chapters/002-architecture-processes-memory-storage-and-wal.md). For now, let’s look at the two tables the clinic uses.

## 3. Read two small tables

The clinic gives each appointment slot a permanent number. Here are two slots on one morning. All names and codes are fictional.

**Table 1 — Appointment schedule**

| slot_id | starts_at |
|---|---|
| 101 | 2026-06-15 09:00 |
| 102 | 2026-06-15 09:30 |

**Table 2 — Current bookings**

| slot_id | visitor_code |
|---|---|
| 101 | V01 |

Which time is still open? Slot 101 appears in both tables. Slot 102 has no booking, so **9:30 is open**. The schedule lists all times, including booked ones.

| Term | Meaning in this example |
|---|---|
| Row | One fact, such as the booking for V01 |
| Column | One named attribute, such as `starts_at` |
| Data type | The kind of value a column stores, such as an integer or a date and time |
| Primary key | A value that uniquely identifies a row and cannot be missing. Here each table uses `slot_id`. |
| Foreign key | A rule requiring the slot in a booking to exist in the schedule |
| Constraint | A rule PostgreSQL checks when data changes. Keys are examples. |
| Join | A way to combine rows from different tables by matching values |
| Index | A lookup structure that can speed up reads and costs space and work on writes. PostgreSQL creates a unique index for a primary key. |

### Read your first SQL query

Suppose the two tables are called `lesson_slots` and `lesson_bookings`. Here is how to find who booked slot 101.

```sql
SELECT visitor_code
FROM lesson_bookings
WHERE slot_id = 101;
```

Read it aloud as “show the visitor code from the bookings table for slot 101.” The answer is `V01`. The semicolon ends the instruction. You can try this query inside the exercise in Section 6 after inserting the first booking.

The two keys answer different questions. The foreign key asks **Does this slot exist?** The primary key on bookings asks **Is this slot already taken?** A foreign key alone would allow two visitors to book the same slot.

This design assumes one appointment per slot and one slot ID per opening. A group class with ten seats needs a different design, such as ten individually numbered seats. A real clinic would also track the clinician, time zone, cancellations and access to sensitive information.

## 4. Where PostgreSQL fits

Applications that frequently create or change small groups of related records are called **transactional** applications. You may hear the term **OLTP**, or online transaction processing. Start by identifying a rule that must stay true when requests overlap.

| Use case | Related records | Example rule |
|---|---|---|
| Appointment scheduling | Slots and bookings | One booking per single-person slot |
| Online shopping | Orders, items and products | An order item must refer to a real product |
| Subscription service | Accounts, plans and subscriptions | An account cannot have two active subscriptions to the same plan |
| Inventory management | Products, warehouses and reservations | Two buyers cannot reserve the last unit |
| Internal service desk | Tickets, teams and status changes | A ticket update and its history entry must be saved together |

These are design goals. PostgreSQL can enforce some with keys or other constraints. Others require careful SQL. For example, an inventory application can reduce stock only when enough remains and check that the update changed a row. Reading the count and later writing a new count without checking for concurrent changes can oversell stock.

### When to consider another system alongside PostgreSQL

| Main requirement | A practical starting point |
|---|---|
| Store millions of large scans or video files | Keep the files in object storage and track their identifiers, locations and ownership in PostgreSQL. |
| Run large historical reports while customers place orders | Try the reports on representative data. If they interfere with orders, evaluate a separate reporting database or analytical warehouse. |
| Repeatedly serve the same expensive result | Consider a cache if the application can handle stale values. Recheck availability in the booking transaction. |
| Search descriptions with ranking and spelling variations | Test PostgreSQL search features first. Compare a dedicated search engine if relevance or response time falls short. |

A single application can use multiple systems. For this clinic, the booking table is authoritative. A cached calendar can suggest an opening. Only a successful booking transaction can confirm it.

## 5. What happens when two requests overlap?

A **transaction** groups work into one unit. `BEGIN` starts it. `COMMIT` saves its changes together. `ROLLBACK` cancels its uncommitted changes. For example, moving a booking should release the old time and reserve the new time together. If the new time is taken, rolling back preserves the original booking.

Imagine both receptionists now try to reserve slot 102 in separate transactions.

| Step | Receptionist A | Receptionist B |
|---|---|---|
| 1 | Sees 102 open | Sees 102 open |
| 2 | Inserts a booking for 102 and leaves the transaction open | Tries to insert a booking for 102 and waits for A |
| 3 | Commits | Receives a duplicate-key error for a plain insert |
| 4 | Confirms the booking | Rolls back the failed transaction and refreshes the schedule |

If A rolls back instead, B can proceed. The database enforces the rule even when both screens originally showed the same information. This example assumes ordinary inserts, no timeouts and no other competing changes.

## 6. Optional exercise — Find the open appointment

Use an existing **disposable PostgreSQL 18 database** with permission to create temporary tables. No administrator role is required. If you have no lab yet, read the results and return after [Chapter 004](chapters/004-build-a-reproducible-postgresql-operations-lab.md).

Open a fresh connection with no work in progress. Run the whole example in order in one session. It creates temporary tables, uses synthetic data and rolls back at the end. If a statement fails, run `ROLLBACK;` in that same session before trying again.

`CREATE TABLE` defines the structure, `INSERT` adds rows, `SELECT` reads them, `UPDATE` changes them and `DELETE` removes them. Here we use a savepoint, a place inside a transaction to which we can undo part of the work.

```sql
BEGIN;

CREATE TEMP TABLE lesson_slots (
    slot_id integer PRIMARY KEY,
    starts_at timestamp NOT NULL
);

CREATE TEMP TABLE lesson_bookings (
    slot_id integer PRIMARY KEY REFERENCES lesson_slots (slot_id),
    visitor_code text NOT NULL
);

INSERT INTO lesson_slots VALUES
    (101, '2026-06-15 09:00'),
    (102, '2026-06-15 09:30');

INSERT INTO lesson_bookings VALUES (101, 'V01');

-- Keep all scheduled slots, then select those with no matching booking.
SELECT s.slot_id, s.starts_at
FROM lesson_slots AS s
LEFT JOIN lesson_bookings AS b ON b.slot_id = s.slot_id
WHERE b.slot_id IS NULL
ORDER BY s.starts_at;

-- Try booking an occupied slot without interrupting the exercise.
INSERT INTO lesson_bookings VALUES (101, 'V02')
ON CONFLICT (slot_id) DO NOTHING
RETURNING slot_id;

-- Rehearse moving V01 to the open slot, then undo just that move.
SAVEPOINT before_move;
UPDATE lesson_bookings SET slot_id = 102
WHERE slot_id = 101 AND visitor_code = 'V01'
RETURNING slot_id, visitor_code;

ROLLBACK TO SAVEPOINT before_move;
SELECT slot_id, visitor_code FROM lesson_bookings;

ROLLBACK;
```

| Result | What you should see | Why |
|---|---|---|
| Open appointment | 102 at 09:30 on June 15 | A left join keeps every slot. An unmatched booking has a missing value, written `NULL`. |
| Duplicate attempt | Zero returned rows | `ON CONFLICT DO NOTHING` skips the duplicate. The application must check the result before claiming success. |
| Temporary move | 102, V01 | `RETURNING` shows the row changed by the update. |
| After undoing the move | 101, V01 | The savepoint restored the earlier booking. The final rollback removes both temporary tables created by the exercise. |

In the query for open times, `s` and `b` are short names for the two tables. The `ON` clause matches their slot IDs. The `WHERE` clause keeps only the slots without a match.

The exercise uses one session to show the rule. The two-receptionist example explains why that rule matters when different sessions write at the same time.

## 7. Check your understanding

1. **Is SQL a database?** SQL is the language. PostgreSQL is the system that processes it.
2. **Would the foreign key alone prevent double booking?** No. Two bookings could reference the same valid slot. Uniqueness in the bookings table stops that.
3. **If the calendar says a slot is free, can the application confirm it immediately?** No. It must confirm that the insert succeeded and the transaction committed.
4. **Does confirmation mean every changed page is already in its data file?** No. With default settings, a regular booking can be recovered from durable WAL even when a data page still needs to be written.
5. **The server answers a connection check, but no one can book. Is the service healthy?** The connection check proves too little. Test the user operation and investigate permissions, waiting transactions and application errors.

That service check is where database reliability engineering (DBRE) and site reliability engineering (SRE) begin.

**Continue to [Chapter 001 — PostgreSQL responsibilities for DBRE and SRE](chapters/001-postgresql-responsibilities-for-dbre-and-sre.md).**

## Official reading

- [About PostgreSQL](https://www.postgresql.org/about/) and [client/server architecture](https://www.postgresql.org/docs/18/tutorial-arch.html)
- [Relational database concepts](https://www.postgresql.org/docs/18/tutorial-concepts.html), [joins](https://www.postgresql.org/docs/18/tutorial-join.html) and [constraints](https://www.postgresql.org/docs/18/ddl-constraints.html)
- [Transactions and savepoints](https://www.postgresql.org/docs/18/tutorial-transactions.html), [temporary tables](https://www.postgresql.org/docs/18/sql-createtable.html), [INSERT and ON CONFLICT](https://www.postgresql.org/docs/18/sql-insert.html), [indexes](https://www.postgresql.org/docs/18/indexes-intro.html) and [how PostgreSQL checks uniqueness during concurrent inserts](https://www.postgresql.org/docs/18/index-unique-checks.html)
- [How a query runs](https://www.postgresql.org/docs/18/query-path.html), [write-ahead logging](https://www.postgresql.org/docs/18/wal-intro.html) and [checkpoints](https://www.postgresql.org/docs/18/wal-configuration.html)
- [Background processes](https://www.postgresql.org/docs/18/monitoring-stats.html), [routine vacuuming](https://www.postgresql.org/docs/18/routine-vacuuming.html) and [standby servers](https://www.postgresql.org/docs/18/warm-standby.html)
