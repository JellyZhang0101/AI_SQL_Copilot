# Architecture

```text
User / Benchmark Case
        |
        v
Schema Inspector + Versioned Prompt
        |
        v
LLM / Offline Generator <--> Content-addressed Cache
        |
        v
Pydantic Structured Output
        |
        v
SQLGlot Safety Guard
        |
        v
Read-only SQLite Executor
        |
        +---------------------> Streamlit / FastAPI / Audit History
        |
        v
Benchmark Result Pair
   |               |
   v               v
Semantic        Strict Contract
Comparator      Comparator
   |               |
   +-------+-------+
           v
Semantic / Strict Accuracy
Latency / Token / Error Reports
```

## v0.4 evaluation boundary

- Semantic Comparator focuses on core business result equivalence.
- Strict Comparator focuses on exact downstream output contract.
- Both execute real SQL results; neither compares SQL strings.
- Safety validation remains before execution and is independent from evaluation leniency.
