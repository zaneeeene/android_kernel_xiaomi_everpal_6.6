# Initial DS28E16 BSP diagnostic

Run: https://github.com/zaneeeene/everpal-6.6-porting/actions/runs/47466425878
Orchestration: bf4cf33b916ef1d686d488e152e89398515d2dd8.
The Image/core build fails on three real battery-driver diagnostics: the
removed OF GPIO flags API, a debug format argument mismatch and a 2928-byte
HMAC stack frame. Device-module linking is blocked and Image is absent.
The required-coverage report contains six unresolved selections; resolving
both battery configuration entries alone does not establish functionality.
The complete source/configuration artifact remains on the run above.
Follow-up sources fix all three compiler failures without suppressing errors.
