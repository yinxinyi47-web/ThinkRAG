from streamlit.testing.v1 import AppTest

at = AppTest.from_file("app.py", default_timeout=180)
at.run()

print("exceptions:", len(at.exception))
for e in at.exception:
    print("--- exception ---")
    print(e.value)
    print(getattr(e, "stack_trace", "")[:2000])

print("titles:", [t.value for t in at.title])
print("markdown blocks:", len(at.markdown))
try:
    print("sidebar radio/selectbox count:", len(at.sidebar))
except Exception as ex:  # noqa: BLE001
    print("sidebar introspect failed:", ex)
print("OK" if not at.exception else "FAILED")
