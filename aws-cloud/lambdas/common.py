"""Shared helpers: DynamoDB state items, event log, S3 data access."""
import json, os, time, uuid, datetime
import boto3

TABLE = os.environ.get("TABLE", "")
BUCKET = os.environ.get("DATA_BUCKET", "")
_ddb = boto3.resource("dynamodb")
_s3 = boto3.client("s3")
table = _ddb.Table(TABLE) if TABLE else None
_cache = {}

STREAMS = ("FALCO", "AIS", "S1")


def now_iso():
    return datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def put_state(sk, status, body=None, **extra):
    item = {"pk": "STATE", "sk": sk, "status": status, "updated": now_iso(),
            "body": json.dumps(body or {}, separators=(",", ":")),
            "ttl": int(time.time()) + 7 * 86400}
    item.update(extra)
    table.put_item(Item=item)
    return item


def get_state(sk):
    it = table.get_item(Key={"pk": "STATE", "sk": sk}).get("Item")
    if not it:
        return None
    return {"status": it.get("status"), "updated": it.get("updated"),
            "body": json.loads(it.get("body") or "{}"), "stage": it.get("stage")}


def all_state():
    out = {}
    for it in table.query(KeyConditionExpression="pk = :p",
                          ExpressionAttributeValues={":p": "STATE"})["Items"]:
        out[it["sk"]] = {"status": it.get("status"), "updated": it.get("updated"),
                         "stage": it.get("stage"), "body": json.loads(it.get("body") or "{}")}
    return out


def log(source, msg, level="info", **data):
    ts = now_iso()
    table.put_item(Item={"pk": "LOG", "sk": f"{ts}#{uuid.uuid4().hex[:6]}", "ts": ts, "source": source,
                         "level": level, "msg": msg, "data": json.dumps(data, default=str),
                         "ttl": int(time.time()) + 2 * 86400})
    print(json.dumps({"source": source, "level": level, "msg": msg, **data}, default=str))


def recent_logs(n=60):
    r = table.query(KeyConditionExpression="pk = :p", ExpressionAttributeValues={":p": "LOG"},
                    ScanIndexForward=False, Limit=n)["Items"]
    return [{"ts": i["ts"], "source": i["source"], "level": i.get("level", "info"), "msg": i["msg"]} for i in r]


def clear_all():
    for pk in ("STATE", "LOG"):
        kw = {"KeyConditionExpression": "pk = :p", "ExpressionAttributeValues": {":p": pk},
              "ProjectionExpression": "pk, sk"}
        while True:
            r = table.query(**kw)
            with table.batch_writer() as bw:
                for it in r["Items"]:
                    bw.delete_item(Key={"pk": it["pk"], "sk": it["sk"]})
            if "LastEvaluatedKey" not in r:
                break
            kw["ExclusiveStartKey"] = r["LastEvaluatedKey"]


def s3_json(key):
    if key not in _cache:
        _cache[key] = json.loads(_s3.get_object(Bucket=BUCKET, Key=key)["Body"].read())
    return _cache[key]


def hhmm(minutes):
    minutes = int(round(minutes))
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def scenario_id():
    from scenarios import SCENARIOS, DEFAULT
    it = table.get_item(Key={"pk": "STATE", "sk": "SCENARIO"}).get("Item") if table else None
    sid = json.loads(it["body"]).get("id") if it else DEFAULT
    return sid if sid in SCENARIOS else DEFAULT


def scenario():
    from scenarios import SCENARIOS
    sid = scenario_id()
    return {"id": sid, **SCENARIOS[sid]}
