"""Axiom capability contract: existing calculation, not a second engine."""
import json
import sys

from .quantity_breaks import compare_quantity_breaks

_MANIFEST_JSON = "{\n  \"contract\": \"axiom-capability/1\",\n  \"program\": {\n    \"id\": \"ezstimate\",\n    \"name\": \"EZstimate\",\n    \"version\": \"0.1.0\"\n  },\n  \"transports\": [\n    {\n      \"kind\": \"python\",\n      \"call\": \"ezstimate.capabilities.execute(request)\"\n    },\n    {\n      \"kind\": \"cli\",\n      \"command\": \"python -m ezstimate.capabilities\",\n      \"stdin\": \"request JSON\",\n      \"stdout\": \"receipt JSON with ok; exit 0 success, 2 error\"\n    },\n    {\n      \"kind\": \"cli\",\n      \"command\": \"python -m ezstimate.capabilities --capabilities\",\n      \"stdout\": \"this manifest\"\n    }\n  ],\n  \"request_envelope\": {\n    \"version\": 1,\n    \"operation\": \"<id>\",\n    \"spec\": \"route and quantities object\"\n  },\n  \"units\": {\n    \"currency\": \"route currency (USD default per engine)\",\n    \"length\": \"mm for length_mm\",\n    \"quantity\": \"integer parts\",\n    \"margin\": \"percent\"\n  },\n  \"effects\": {\n    \"read\": \"Pure calculation, no persisted data or external effects\"\n  },\n  \"operations\": [\n    {\n      \"id\": \"quantity_breaks\",\n      \"summary\": \"Compare draft quotes for explicitly supplied route rates and lot sizes\",\n      \"category\": \"estimating\",\n      \"effect\": \"read\",\n      \"inputs\": {\n        \"spec\": \"route and quantities object\"\n      },\n      \"receipt\": [\n        \"status\",\n        \"currency\",\n        \"quotes\",\n        \"lowest_sell_each_quantity\",\n        \"note\"\n      ],\n      \"status\": \"experimental\",\n      \"requires\": \"Explicit rates; draft only, not price approval\"\n    }\n  ]\n}"


def manifest():
    return json.loads(_MANIFEST_JSON)


def execute(request):
    if not isinstance(request, dict) or set(request) != {'version','operation','spec'}:
        raise ValueError('Invalid request envelope')
    if type(request['version']) is not int or request['version'] != 1 or request['operation'] != 'quantity_breaks':
        raise ValueError('Unsupported version or operation')
    return compare_quantity_breaks(request['spec'])


def main():
    if sys.argv[1:] == ['--capabilities']:
        print(json.dumps(manifest(), sort_keys=True))
        return 0
    try:
        if sys.argv[1:]:
            raise ValueError('Unexpected arguments')
        raw = sys.stdin.buffer.read(1000001)
        if len(raw) > 1000000:
            raise ValueError('Request exceeds 1 MB')
        result = json.dumps({'ok':True, **execute(json.loads(raw))}, allow_nan=False, sort_keys=True)
    except (ValueError, TypeError, KeyError, AttributeError, ArithmeticError, UnicodeError) as exc:
        print(json.dumps({'ok':False,'error':str(exc)}))
        return 2
    print(result)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
