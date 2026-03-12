# Django Freight Tracking

A pluggable, async freight tracking module for Django applications. Built to handle multi-carrier shipment tracking in production, where each carrier exposes a completely different API and polling strategy.

---

## The Problem

In logistics systems, tracking shipments across multiple carriers is harder than it looks:

- **Each carrier has a different API**: some expose bulk endpoints (give me everything new since ID `X`), others require polling per tracking code.
- **Status codes are carrier-specific**: "OC" in one carrier means "Delivered", in another it means "Out for delivery". Your application shouldn't know about that.
- **Events come in duplicate**: the same event can arrive multiple times. Storing duplicates breaks order history.
- **Adding a new carrier should not require changing core logic** — only plugging in a new adapter.

This module solves all of that.

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────┐
│                    Celery Beat (5 min)                  │
└──────────────────────────┬──────────────────────────────┘
                           │ poll_all_carriers()
                           ▼
              ┌────────────────────────┐
              │   For each active      │
              │   Carrier in DB        │
              └──────────┬─────────────┘
                         │
           ┌─────────────▼─────────────┐
           │      AdapterFactory        │
           │  (dynamic class loading)   │
           └──────┬──────────┬──────────┘
                  │          │
    supports_bulk_polling?   │
          YES │              │ NO
              ▼              ▼
    ┌──────────────┐  ┌──────────────────┐
    │  Bulk Poll   │  │  Pull per        │
    │  (cursor)    │  │  tracking number │
    └──────┬───────┘  └────────┬─────────┘
           │                   │
           ▼                   ▼
    ┌─────────────────────────────────┐
    │         StatusNormalizer        │
    │  original_status → unified      │
    │  deduplication by (shipment,    │
    │  timestamp, unified_status)     │
    └───────────────┬─────────────────┘
                    │
                    ▼
           ┌────────────────┐
           │  TrackingEvent │
           │  (persisted)   │
           └────────────────┘
```

---

## Two Polling Strategies

A key design decision was supporting **two fundamentally different carrier APIs** without polluting the core logic.

### 1. Bulk Polling (cursor-based)

Used by carriers that provide a "give me everything new since ID X" endpoint. More efficient: a single API call fetches events for all shipments at once.

```python
occurrences, last_id = adapter.fetch_new_occurrences(since_id=carrier.last_polled_id)
# After processing, persist the cursor:
Carrier.objects.filter(id=carrier.id).update(last_polled_id=last_id)
```

Each occurrence is matched against known invoices in the system. If a match is found, a `Shipment` is created automatically (no pre-registration needed).

### 2. Pull per Tracking Number

Used by carriers that require explicit polling per shipment (e.g. a REST or SOAP endpoint that takes a tracking code and returns events for that code only).

```python
for shipment in Shipment.objects.filter(carrier=carrier, is_active=True):
    raw_data = adapter.fetch_tracking(shipment.tracking_number)
    events = adapter.parse_events(raw_data)
    StatusNormalizer.process_events(shipment, carrier, events)
```

The carrier sets `supports_bulk_polling = False` in its adapter and the orchestrator handles the rest automatically.

---

## Key Design Decisions

### Adapter Pattern with Dynamic Loading

Carriers are registered in the database, not in code. The `adapter_class` field stores the full Python import path:

```json
{
  "code": "my-carrier",
  "adapter_class": "tracking.adapters.my_carrier.MyCarrierAdapter",
  "config": { "base_url": "https://api.mycarrier.com", "token": "..." }
}
```

`AdapterFactory` loads the class at runtime:

```python
module_path, class_name = carrier.adapter_class.rsplit('.', 1)
module = importlib.import_module(module_path)
adapter_class = getattr(module, class_name)
return adapter_class(carrier)
```

**Why:** Adding a new carrier requires zero changes to core logic — just drop in a new adapter file and register the carrier in the admin. No `if carrier == 'X'` conditionals anywhere.

### Status Normalization

Each carrier uses its own status vocabulary. The `StatusMapping` model stores the translation table per carrier, managed via Django admin:

| carrier | original_value | unified_value    |
|---------|---------------|------------------|
| fedex   | `OD`          | `SAIU_PARA_ENTREGA` |
| correios | `BDE`        | `ENTREGUE`       |
| correios | `BDI`        | `PROBLEMA_NA_ENTREGA` |

The `StatusNormalizer` looks up the mapping at processing time. If no mapping is found for a status, the event is skipped and a warning is logged — preventing garbage data from reaching the application layer.

### Deduplication

Events are deduplicated by `(shipment, carrier, event_timestamp, unified_status)`. The same physical event can arrive in multiple polling cycles; only the first occurrence is stored.

### Retry with Celery

All polling tasks use `bind=True, max_retries=3, default_retry_delay=60`. On transient failures (network, carrier API down), Celery retries automatically without intervention.

---

## Module Structure

```
tracking/
├── adapters/
│   ├── base.py          # BaseTMSAdapter — abstract interface
│   ├── factory.py       # AdapterFactory — dynamic class loading
│   ├── correios.py      # Pull-based adapter example
│   └── global_cargo.py  # Bulk-polling adapter example
│
├── domain/              # Django models (single source of truth)
│   ├── carrier.py       # Carrier — registered transporters
│   ├── shipment.py      # Shipment — one per (carrier, tracking_number)
│   ├── tracking_event.py # TrackingEvent + UnifiedStatus enum
│   └── status_mapping.py # StatusMapping — per-carrier translation table
│
├── normalizer/
│   └── engine.py        # StatusNormalizer — maps, deduplicates, persists
│
├── tasks/
│   └── polling.py       # Celery tasks: poll_all_carriers, bulk, pull
│
├── api/
│   ├── viewsets.py      # REST endpoints (DRF)
│   ├── serializers.py
│   └── urls.py
│
└── management/commands/
    ├── run_polling.py         # Manual polling trigger
    ├── seed_carriers.py       # Load initial carrier data
    └── create_test_tracking_data.py
```

---

## Data Model

```
Carrier
  ├── code (slug, unique)
  ├── adapter_class (import path)
  ├── config (JSONField — URL, token, etc.)
  ├── polling_interval (seconds)
  └── last_polled_id (cursor for bulk mode)

Shipment
  ├── carrier → Carrier
  ├── tracking_number
  ├── reference_id (links to your Order/OS)
  └── is_active

TrackingEvent
  ├── shipment → Shipment
  ├── carrier → Carrier
  ├── unified_status (canonical enum)
  ├── original_status (raw from carrier)
  ├── event_timestamp
  ├── location
  ├── description
  └── raw_payload (JSONField — original response preserved)

StatusMapping
  ├── carrier → Carrier
  ├── original_value
  └── unified_value (UnifiedStatus choice)
```

**UnifiedStatus choices:**
`PEDIDO_CRIADO` · `COLETADO` · `EM_TRANSITO` · `SAIU_PARA_ENTREGA` · `ENTREGUE` · `PROBLEMA_NA_ENTREGA` · `DEVOLVIDO` · `CANCELADO`

---

## REST API

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/tracking/carriers/` | List active carriers |
| GET | `/tracking/orders/{order_id}/events/` | Full event history for an order |
| GET | `/tracking/orders/{order_id}/events/status/` | Current status (latest event) |
| GET | `/tracking/status-mappings/` | List all carrier status translations |

---

## Adding a New Carrier

1. Create `tracking/adapters/my_carrier.py`:

```python
from tracking.adapters.base import BaseTMSAdapter

class MyCarrierAdapter(BaseTMSAdapter):
    supports_bulk_polling = True  # or False for pull mode

    def fetch_new_occurrences(self, since_id=None):
        resp = requests.get(
            self.config['base_url'] + '/occurrences',
            headers={'Authorization': f"Bearer {self.config['token']}"},
            params={'since_id': since_id},
        )
        data = resp.json()
        return data['items'], data['last_id']

    def parse_occurrence(self, occurrence):
        return {
            'tracking_number': occurrence['nf_number'],
            'invoice_key': occurrence.get('nf_key', ''),
            'invoice_number': occurrence['nf_number'],
            'original_status': occurrence['status_code'],
            'event_timestamp': parse_datetime(occurrence['occurred_at']),
            'description': occurrence.get('description', ''),
            'location': occurrence.get('city', ''),
            'raw_payload': occurrence,
        }
```

2. Register via Django admin or `seed_carriers` command:

```json
{
  "code": "my-carrier",
  "name": "My Carrier",
  "adapter_class": "tracking.adapters.my_carrier.MyCarrierAdapter",
  "is_active": true,
  "polling_interval": 300,
  "config": {
    "base_url": "https://api.mycarrier.com",
    "token": "secret"
  }
}
```

3. Add status mappings in the admin (`StatusMapping`). Done.

---

## Running Locally

```bash
# Dependencies
pip install django celery django-rest-framework

# Broker (RabbitMQ or Redis)
docker run -d -p 5672:5672 rabbitmq:3-management

# Run migrations
python manage.py migrate

# Seed initial carriers
python manage.py seed_carriers

# Start Celery worker + beat
celery -A your_project worker --loglevel=info &
celery -A your_project beat --loglevel=info &

# Or trigger polling manually
python manage.py run_polling --carrier my-carrier
```

---

## Tech Stack

- **Python 3.10+**
- **Django 4.x** — ORM, models, management commands
- **Django REST Framework** — API layer
- **Celery** — async task queue + beat scheduler
- **RabbitMQ** — message broker
- **PostgreSQL** — primary database (JSONField for raw payloads)

---

## What I Learned Building This

The hardest part wasn't the code — it was figuring out the right abstraction boundary. The first version had `if carrier.code == 'correios': ...` scattered everywhere. Replacing that with the adapter pattern and dynamic loading made the system genuinely extensible: the last carrier I added took under an hour, including tests, and required touching exactly one file.

The bulk vs. pull distinction also came from real pain: the initial implementation polled every shipment individually for all carriers. When one carrier had 3,000 active shipments and a rate limit of 10 req/s, that meant 5 minutes of API calls per polling cycle — and we were polling every 5 minutes. The bulk cursor approach collapsed that to a single API call regardless of shipment count.
