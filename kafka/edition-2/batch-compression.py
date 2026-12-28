"""Offline gzip experiment on value bytes only. No Kafka traffic."""
import gzip
import random
import statistics
import time


def corpus(structured):
    rng = random.Random(49)
    partitions = [[] for _ in range(12)]
    for i in range(1200):
        pos = i % 100
        size = 1024 if pos < 80 else 4096 if pos < 95 else 16384
        if structured:
            prefix = f'{{"order":{i},"status":"packed","items":"'.encode()
            room = size - len(prefix) - 2
            body = (b"sku-104," * (room // 8 + 1))[:room]
            value = prefix + body + b'"}'
        else:
            value = rng.randbytes(size)
        partitions[i % 12].append(value)
    return partitions


def chunks(records, limit):
    if limit <= 0:
        raise ValueError("Limit must be positive")
    buf = bytearray()
    for record in records:
        if buf and len(buf) + len(record) > limit:
            yield bytes(buf)
            buf.clear()
        buf.extend(record)
    if buf:
        yield bytes(buf)


def measure(blocks):
    def encode():
        return [gzip.compress(b, compresslevel=6, mtime=0) for b in blocks]

    warm = encode()
    if any(gzip.decompress(z) != b for z, b in zip(warm, blocks)):
        raise RuntimeError("Round trip failed")
    samples = []
    for _ in range(5):
        start = time.process_time_ns()
        result = encode()
        samples.append(time.process_time_ns() - start)
        del result
    raw = sum(map(len, blocks))
    stored = sum(map(len, warm))
    return stored / raw, statistics.median(samples) / 1e6


def main():
    print("input limit_KiB blocks ratio median_CPU_ms")
    for structured in (True, False):
        parts = corpus(structured)
        for limit in (16384, 65536):
            blocks = [b for part in parts for b in chunks(part, limit)]
            ratio, cpu = measure(blocks)
            print("orders" if structured else "random",
                  limit // 1024, len(blocks), f"{ratio:.4f}", f"{cpu:.2f}")


if __name__ == "__main__":
    main()
