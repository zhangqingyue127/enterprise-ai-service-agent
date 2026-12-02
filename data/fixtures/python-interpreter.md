# Checking the active Python interpreter

Synthetic troubleshooting note for the fictional Cedar service desk.

## Collect the interpreter path

If an editor reports `ModuleNotFoundError`, ask for the interpreter path printed by the failing run. A shell opened in the same directory may still select a different interpreter.

```python
# This line is a Python comment inside the example.
import sys
print(sys.executable)
```

## Compare the two runs

Run the same three lines in the editor and in the project shell. Compare the complete paths. If they differ, select the project interpreter in the editor and repeat the original import. Record both paths and the outcome in the handoff.
