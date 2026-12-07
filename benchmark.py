"""Ishlatish: python benchmark.py http://localhost:5000 200
Bahoni 1-sonli o'quvchi/fanga yuboradi (baho 2 -> xabarnoma ishga tushadi)."""
import statistics, sys, time
import requests

base = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5000"
n = int(sys.argv[2]) if len(sys.argv) > 2 else 100
requests.post(base + "/students/save", data={"full_name": "Test", "class_name": "1-A", "parent_contact": "1"})
requests.post(base + "/subjects", data={"name": "Test", "teacher": "T"})
times = []
for _ in range(n):
    t = time.perf_counter()
    requests.post(base + "/grades", data={"student_id": 1, "subject_id": 1, "value": 2}, allow_redirects=False)
    times.append((time.perf_counter() - t) * 1000)
times.sort()
print(f"So'rovlar: {n}  o'rtacha: {statistics.mean(times):.1f} ms  "
      f"mediana: {statistics.median(times):.1f} ms  p95: {times[int(n*0.95)-1]:.1f} ms")
