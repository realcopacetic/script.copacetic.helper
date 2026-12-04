# Comments removed or rewritten: `resources/lib/builders/builder_config.py`

Copied verbatim by cleanup batch H6; line numbers are main at 81b3963. Deleted in F1.


## (module)

- L55:
  ```
  # Read-side resolver inputs — resolved on demand, never written as builders.
  ```
  → rewritten: Read-side resolver inputs, resolved on demand and never written by a builder.
- L61:
  ```
  # Every template input folder a skin may provide: resolver inputs plus the
  # write-side builders, whose keys are their folder names. Deriving the builder
  # half from BUILDER_CONFIG keeps the opt-in signal in sync when a builder is added.
  ```
  → rewritten: Every template folder a skin may provide; deriving the builder half from BUILDER_CONFIG keeps it in sync when a builder is added.
