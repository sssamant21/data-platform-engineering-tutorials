"""Offline AWS service-model exercises. No account, credential, or external endpoint."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json, os, re, runpy, shlex, subprocess, sys, threading
from urllib.parse import parse_qs, urlsplit
from awscli.botocore import UNSIGNED
from awscli.botocore.config import Config
from awscli.botocore.session import get_session
from awscli.botocore.stub import Stubber

course = Path(__file__).resolve().parents[2] / "edition-2"


def check(ok, why):
    if not ok:
        raise RuntimeError(why)


def versions():
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            url = urlsplit(self.path)
            calls.append((url.path, parse_qs(url.query)))
            second = len(calls) == 2
            result = {
                "kafkaVersions": [
                    {"version": "4.1.2" if second else "4.0.0", "status": "ACTIVE"},
                    {"version": "old", "status": "DEPRECATED"},
                ]
            }
            if not second:
                result["nextToken"] = "fixture"
            body = json.dumps(result).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            (cmd,) = re.findall(
                r"```bash\n(aws kafka list-kafka-versions.*?)```",
                next(course.glob("099-*md")).read_text(),
                re.S,
            )
            args = shlex.split(cmd.replace("\\\n", " "))
            check(args[:3] == ["aws", "kafka", "list-kafka-versions"], "command")
            cli = [
                sys.executable,
                "-m",
                "awscli",
                *args[1:],
                "--no-sign-request",
                "--endpoint-url",
                f"http://127.0.0.1:{server.server_port}",
            ]
            env = dict(
                PATH=os.environ["PATH"],
                PYTHONPATH=os.getenv("PYTHONPATH", ""),
                AWS_CONFIG_FILE=os.devnull,
                AWS_SHARED_CREDENTIALS_FILE=os.devnull,
                AWS_EC2_METADATA_DISABLED="true",
            )
            result = json.loads(subprocess.check_output(cli, env=env, timeout=15))
        finally:
            server.shutdown()
            thread.join()
    check(
        result == ["4.0.0", "4.1.2"]
        and calls
        == [
            ("/v1/kafka-versions", {}),
            ("/v1/kafka-versions", {"nextToken": ["fixture"]}),
        ],
        (result, calls),
    )
    print(
        "099 CLI paginated twice, excluded deprecated entries, synthetic active versions",
        result,
    )
    return result


def stub(service):
    return get_session().create_client(
        service,
        region_name="us-east-1",
        config=Config(signature_version=UNSIGNED),
        endpoint_url="http://127.0.0.1:1",
    )


def placement(subnets):
    # Synthetic metadata only. Matching a role label does not prove the pod acquired it.
    eks, ec2 = stub("eks"), stub("ec2")
    with Stubber(eks) as queue:
        queue.add_response(
            "describe_cluster",
            {"cluster": {"name": "orders", "resourcesVpcConfig": {"vpcId": "vpc-lab"}}},
            {"name": "orders"},
        )
        queue.add_response(
            "describe_pod_identity_association",
            {
                "association": {
                    "clusterName": "orders",
                    "namespace": "streaming",
                    "serviceAccount": "dashboard",
                    "roleArn": "arn:aws:iam::000000000000:role/orders-reader",
                }
            },
            {"clusterName": "orders", "associationId": "a-demo"},
        )
        vpc = eks.describe_cluster(name="orders")["cluster"]["resourcesVpcConfig"][
            "vpcId"
        ]
        association = eks.describe_pod_identity_association(
            clusterName="orders", associationId="a-demo"
        )["association"]

        def matches(binding):
            return all(binding.get(key) == value for key, value in {
                "clusterName": "orders",
                "namespace": "streaming",
                "serviceAccount": "dashboard",
                "roleArn": "arn:aws:iam::000000000000:role/orders-reader",
            }.items())

        check(matches(association), "binding")
        for field, other in [
            ("namespace", "apps"), ("clusterName", "other"), ("serviceAccount", "writer"),
            ("roleArn", "arn:aws:iam::111111111111:role/orders-reader"),
        ]:
            check(not matches(association | {field: other}), field)
    rows = [
        {
            "SubnetId": name,
            "AvailabilityZoneId": f"use1-az{i}",
            "VpcId": vpc,
            "State": "available",
        }
        for i, name in enumerate(subnets, 1)
    ]
    with Stubber(ec2) as queue:
        queue.add_response(
            "describe_subnets", {"Subnets": rows[::-1]}, {"SubnetIds": subnets}
        )
        actual = ec2.describe_subnets(SubnetIds=subnets)["Subnets"]

    def allowed(data):
        return (
            isinstance(data, list) and len(data) == 3
            and all(isinstance(r, dict) and all(
                isinstance(r.get(k), str) and r[k].strip() and r[k] == r[k].strip()
                for k in ("SubnetId", "VpcId", "State", "AvailabilityZoneId")
            ) for r in data)
            and {r["SubnetId"] for r in data} == set(subnets)
            and all(r["VpcId"] == vpc and r["State"] == "available" for r in data)
            and len({r["AvailabilityZoneId"] for r in data}) == 3
        )

    check(
        allowed(actual)
        and not allowed(actual[:-1])
        and not allowed(actual[:-1] + [dict(actual[-1], VpcId="vpc-other")])
        and not allowed(
            actual[:-1]
            + [dict(actual[-1], AvailabilityZoneId=actual[0]["AvailabilityZoneId"])]
        ),
        "placement",
    )
    for key in ("SubnetId", "VpcId", "State", "AvailabilityZoneId"):
        incomplete = {k: v for k, v in actual[0].items() if k != key}
        for row in (incomplete, incomplete | {key: None}, incomplete | {key: " "}):
            check(not allowed([row] + actual[1:]), key)
    print("097/098 rejected 12 missing, null or blank subnet attributes")
    print(
        "097/098 simulated EKS VPC and Pod Identity binding, missing subnet, cross-VPC and duplicate zone rejected"
    )
    return [r["AvailabilityZoneId"] for r in actual]


def cluster(active):
    sizes = runpy.run_path(str(course / "msk-storage.py"))
    minima = [sizes["size"](2560, h, 600)[1] for h in (48, 60)]
    check(minima == [660, 811], "minima")
    subnets = [f"subnet-{i:08d}" for i in range(3)]

    def acceptable(version, storage, zones, hours=48):
        return (
            isinstance(version, str) and version in active
            and type(storage) is int
            and type(hours) is int and hours in (48, 60)
            and storage >= sizes["size"](2560, hours, storage)[1]
            and isinstance(zones, list)
            and all(isinstance(z, str) and z.strip() and z == z.strip() for z in zones)
            and len(set(zones)) == len(zones) == 3
        )

    zones = placement(subnets)
    check(
        not acceptable("old", 700, zones)
        and not acceptable("4.1.2", 600, zones)
        and not acceptable("4.1.2", 700, ["a", "a", "c"])
        and acceptable("4.1.2", 700, zones),
        "preflight",
    )
    for hours, minimum in zip((48, 60), minima):
        for size in (minimum - 1, minimum, minimum + 1):
            check(acceptable("4.1.2", size, zones, hours) == (size >= minimum), "preflight")
            check((sizes["size"](2560, hours, size)[2] >= 0) == (size >= minimum), "margin")
    check(not acceptable("4.1.2", 700, zones, 60), "longer replay")
    check(not acceptable("4.1.2", 850, zones, 48.0), "invalid duration")
    print("099 six storage boundaries, 700 GiB accepted for 48 hours and held for 60")
    for bad in (None, True, 700.0, "700"):
        check(not acceptable("4.1.2", bad, zones), "storage type")
    for invalid in (None, "ABC", ["a", "b", ""], ["a", None, "c"]):
        check(not acceptable("4.1.2", 700, invalid), "invalid zones")
    req = {
        "ClusterName": "orders-lab",
        "Provisioned": {
            "BrokerNodeGroupInfo": {
                "ClientSubnets": subnets,
                "InstanceType": "kafka.m5.large",
                "StorageInfo": {"EbsStorageInfo": {"VolumeSize": 700}},
            },
            "NumberOfBrokerNodes": 3,
            "KafkaVersion": "4.1.2",
            "ClientAuthentication": {"Sasl": {"Iam": {"Enabled": True}}},
            "EncryptionInfo": {
                "EncryptionInTransit": {"ClientBroker": "TLS", "InCluster": True}
            },
        },
    }
    arn = "arn:aws:kafka:us-east-1:000000000000:cluster/orders-lab/example"
    kafka = stub("kafka")
    with Stubber(kafka) as queue:
        queue.add_response(
            "create_cluster_v2",
            {"ClusterArn": arn, "State": "CREATING", "ClusterType": "PROVISIONED"},
            req,
        )
        active = {
            "State": "ACTIVE",
            "ClusterArn": arn,
            "CurrentVersion": "test-version",
            "Provisioned": {
                "NumberOfBrokerNodes": 3,
                "BrokerNodeGroupInfo": req["Provisioned"]["BrokerNodeGroupInfo"],
                "CurrentBrokerSoftwareInfo": {"KafkaVersion": "4.1.2"},
            },
        }
        queue.add_response(
            "describe_cluster_v2", {"ClusterInfo": active}, {"ClusterArn": arn}
        )
        queue.add_response(
            "get_bootstrap_brokers",
            {
                "BootstrapBrokerStringSaslIam": "a.invalid:9098,b.invalid:9098",
                "BootstrapBrokerStringTls": "a.invalid:9094",
            },
            {"ClusterArn": arn},
        )
        check(kafka.create_cluster_v2(**req)["State"] == "CREATING", "provision")
        observed = kafka.describe_cluster_v2(ClusterArn=arn)["ClusterInfo"]
        check(
            observed["State"] == "ACTIVE" and observed["ClusterArn"] == arn, "readiness"
        )
        brokers = kafka.get_bootstrap_brokers(ClusterArn=arn)[
            "BootstrapBrokerStringSaslIam"
        ]
        check(all(x.endswith(":9098") for x in brokers.split(",")), "IAM listener")

        def expansion(info, total):
            if not isinstance(info, dict) or not isinstance(info.get("Provisioned"), dict):
                return None
            current = info["Provisioned"].get("NumberOfBrokerNodes")
            version = info.get("CurrentVersion")
            if (
                type(total) is not int
                or info.get("ClusterArn") != arn
                or info.get("State") != "ACTIVE"
                or not isinstance(version, str) or not version.strip() or version != version.strip()
                or type(current) is not int or current < 1 or current % len(zones)
                or total <= current
                or total % len(zones)
            ):
                return None
            return dict(
                ClusterArn=info["ClusterArn"],
                CurrentVersion=info["CurrentVersion"],
                TargetNumberOfBrokerNodes=total,
            )

        for key in ("CurrentVersion", "State", "Provisioned", "ClusterArn"):
            check(expansion({k:v for k,v in observed.items() if k != key}, 6) is None, key)
        for invalid in (True, 0, 2, 3.0, None, "3"):
            changed = observed | {"Provisioned": {"NumberOfBrokerNodes": invalid}}
            check(expansion(changed, 6) is None, "invalid current count")
        check(expansion(observed | {"CurrentVersion": " "}, 6) is None, "blank token")
        print("100 rejected 11 incomplete or invalid expansion observations")
        check(
            all(expansion(observed, n) is None for n in (2, 3, 4, 5, 6.0, None))
            and expansion(dict(observed, ClusterArn="other"), 6) is None
            and expansion(dict(observed, State="UPDATING"), 6) is None
            and expansion(dict(observed, CurrentVersion=""), 6) is None,
            "unsafe expansion",
        )
        op = "arn:aws:kafka:us-east-1:000000000000:cluster-operation/orders-lab/example/change"
        queue.add_response(
            "update_broker_count",
            {"ClusterArn": arn, "ClusterOperationArn": op},
            {
                "ClusterArn": arn,
                "CurrentVersion": "test-version",
                "TargetNumberOfBrokerNodes": 6,
            },
        )
        check(
            kafka.update_broker_count(**expansion(observed, 6))["ClusterOperationArn"]
            == op,
            "expansion",
        )
        queue.assert_no_pending_responses()
    print(
        "100 simulated 3 to 6 total brokers, held non-expansions, uneven targets, absent version and busy state"
    )
    print(
        "098/099 stubbed private IAM bootstrap, MSK request shape and per-broker minima",
        minima,
    )


def metrics():
    lesson = runpy.run_path(str(course / "msk-spend.py"))
    cw = stub("cloudwatch")
    t = datetime(2026, 12, 1, tzinfo=timezone.utc)
    names = [
        "BytesInPerSec",
        "BytesOutPerSec",
        "CpuUser",
        "CpuSystem",
        "KafkaDataLogsDiskUsed",
    ]
    queries = []
    values = []
    for broker, row in lesson["DURING"].items():
        for i, (metric, value) in enumerate(zip(names, row)):
            ident = f"b{broker}m{i}"
            dims = [
                {"Name": "Cluster Name", "Value": "orders-lab"},
                {"Name": "Broker ID", "Value": str(broker)},
            ]
            queries.append(
                {
                    "Id": ident,
                    "MetricStat": {
                        "Metric": {
                            "Namespace": "AWS/Kafka",
                            "MetricName": metric,
                            "Dimensions": dims,
                        },
                        "Period": 60,
                        "Stat": "Average",
                    },
                }
            )
            values.append(
                {
                    "Id": ident,
                    "Timestamps": [t],
                    "Values": [float(value)],
                    "StatusCode": "Complete",
                }
            )
    req = dict(MetricDataQueries=queries, StartTime=t, EndTime=t + timedelta(minutes=1))

    def decode(rows):
        if not isinstance(rows, list) or any(
            not isinstance(r, dict) or not isinstance(r.get("Id"), str) for r in rows
        ):
            return None
        by_id = {r["Id"]: r for r in rows}
        if len(rows) != len(queries) or set(by_id) != {q["Id"] for q in queries}:
            return None
        if any(
            r.get("Timestamps") != [t]
            or r.get("StatusCode") != "Complete"
            or not isinstance(r.get("Values"), list) or len(r["Values"]) != 1
            for r in rows
        ):
            return None
        return {
            b: lesson["Broker"](*(by_id[f"b{b}m{i}"]["Values"][0] for i in range(5)))
            for b in [1, 2, 3]
        }

    def single_page(response):
        # This fixture expects one complete minute in one response.
        if not isinstance(response, dict) or "NextToken" in response:
            return None
        return decode(response.get("MetricDataResults"))

    with Stubber(cw) as queue:
        queue.add_response("get_metric_data", {"MetricDataResults": values[::-1]}, req)
        response = cw.get_metric_data(**req)
        sample = response["MetricDataResults"]
        check(single_page(response) == decode(sample), "complete response")
        check(single_page(response | {"NextToken": "another"}) is None, "pagination")
        for i, row in enumerate(sample):
            for field in ("Id", "Timestamps", "Values", "StatusCode"):
                incomplete = {k:v for k,v in row.items() if k != field}
                check(decode(sample[:i] + [incomplete] + sample[i+1:]) is None, field)
        print("100 held all 60 single-field omissions and a paginated response")
        check(
            lesson["summarize"](decode(sample)) == (2.5, 6.5, 142 / 3, 2, 74), "summary"
        )
        check(
            decode(sample[:-1]) is None
            and decode([{k:v for k,v in sample[0].items() if k != "Values"}] + sample[1:]) is None
            and decode(sample[1:] + sample[1:2]) is None
            and decode([dict(sample[0], StatusCode="PartialData")] + sample[1:]) is None
            and decode(
                [dict(sample[0], Timestamps=[t - timedelta(minutes=1)])] + sample[1:]
            )
            is None,
            "stale",
        )
    cost = lesson["monthly_cost"](3, Decimal(".20"), [(360, 700), (360, 800)])
    check(cost == 657, "cost")
    print(
        "100 CloudWatch fixture 15 series, missing, duplicate, partial and shifted data held, peak 74%, mean 47.3%, fictional USD",
        cost,
    )


if __name__ == "__main__":
    os.environ.update(
        AWS_CONFIG_FILE=os.devnull,
        AWS_SHARED_CREDENTIALS_FILE=os.devnull,
        AWS_EC2_METADATA_DISABLED="true",
    )
    cluster(versions())
    metrics()
