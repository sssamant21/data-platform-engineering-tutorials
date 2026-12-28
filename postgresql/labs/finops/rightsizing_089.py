"""Chapter 089. Compare steady monthly USD costs. Never grants approval."""
import csv
import sys
from decimal import Decimal, InvalidOperation

ITEMS = ("compute", "storage", "iops_throughput", "backup_wal", "network",
         "monitoring_support", "other_operations")
SCENARIOS = ("baseline", "smaller_compute", "storage_tier_change", "retention_optimization")


def amount(value):
    try:
        x = Decimal(value.strip())
    except InvalidOperation as exc:
        raise ValueError("Missing or invalid number. Enter explicit zero if verified.") from exc
    if not x.is_finite() or x < 0:
        raise ValueError("Use finite nonnegative costs and volumes")
    return x


def compare(stream):
    reader = csv.DictReader(stream, strict=True)
    headers = reader.fieldnames or []
    required = {"scenario", "one_time_migration_usd", "successful_business_operations"}
    required.update(k + "_monthly_usd" for k in ITEMS)
    if len(headers) != len(set(headers)) or not required.issubset(headers):
        raise ValueError("Check Chapter 089 input headers")
    costs = {}
    volumes = set()
    for row in reader:
        if None in row or None in row.values():
            raise ValueError("Wrong column count")
        name = row["scenario"].strip()
        if name not in SCENARIOS or name in costs:
            raise ValueError("Unknown or duplicate scenario")
        volume = amount(row["successful_business_operations"])
        if not volume or volume != volume.to_integral_value():
            raise ValueError("Use positive whole business operation counts")
        volumes.add(volume)
        total = sum(amount(row[k + "_monthly_usd"]) for k in ITEMS)
        costs[name] = total, amount(row["one_time_migration_usd"])
    if len(costs) != len(SCENARIOS) or len(volumes) != 1 or costs["baseline"][1]:
        raise ValueError("Require four scenarios, equal demand and zero baseline migration")
    volume = volumes.pop()
    results = {}
    for name, (total, migration) in costs.items():
        savings = costs["baseline"][0] - total
        results[name] = (total, savings, 12 * savings - migration,
                         migration / savings if savings > 0 else None,
                         total * 1000000 / volume)
    return results


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8-sig", newline="") as source:
        results = compare(source)
    print("Forecast only | monthly USD | savings USD/mo | year-one net USD | payback months | USD/M ops")
    for name in SCENARIOS:
        print(name, *("N/A" if v is None else f"{v:.2f}" for v in results[name]), sep=" | ")
