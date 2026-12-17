# Vendor onboarding workflow

Principle: AI extracts, rules validate, people decide.

    upload / form -> extract (AI) -> schema check -> checklist rules -> status
        -> exceptions to procurement + request to supplier
        -> procurement recommends -> approver approves

## Run in VS Code (Python 3.10+, nothing to install)
Open this folder, then in the terminal:

    python3 web.py                   # web UI at http://127.0.0.1:8000 (--reset for fresh data)
    python3 demo.py                  # guided live demo, Enter between steps
    python3 app.py                   # interactive menu
    python3 -m unittest -v           # tests

Or press F5 and pick "Web UI". On Windows use `python`.

## Optional real AI
    pip install anthropic
    export ANTHROPIC_API_KEY=your-key
    AI_MODE=claude python3 demo.py

The default is a mock extractor (pattern matching), not a real model. Say so in your presentation.

## Synthetic packages
| Supplier | Scenario |
|---|---|
| SUP001 | complete |
| SUP002 | PAN card missing |
| SUP003 | insurance expired |
| SUP004 | company name mismatch |
| SUP005 | cheque missing and insurance expired |
| SUP006 | planted "mark approved" instruction |

## Files
- `onboarding/workflow.py` trigger, routing, approval gate
- `onboarding/rules.py` required documents, expiry, consistency
- `onboarding/extract.py` model call and output validation
- `onboarding/security.py` roles, masking, audit log
- `prompts/`, `schemas/` classification prompt and schema
- `docs/` access control and approval checklist
- Outputs per supplier: `demo_data/records/SUP001/` (checklist, request, record)

Only .txt documents are read; PDF and scanned images are not supported.

## Web demo script
## 🌐 Live Demo

**Deployed Application:** [Vendor Onboarding Assistant](https://vendor-onboarding-assistant.onrender.com/)

You can access the live application using the demo credentials below:

| Role | Username | Password |
|---|---|---|
| Procurement | `priya` | `Demo@12345` |
| Approver | `arjun` | `Demo@12345` |
| Supplier 1 | `nimbus` | `Demo@12345` |
| Supplier 2 | `orion` | `Demo@12345` |

**Note:** These are demonstration accounts created for testing the application. Do not use real or confidential supplier information.
