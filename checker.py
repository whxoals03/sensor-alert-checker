import csv

THRESHOLD = 58

with open("sensor_log.csv", newline="", encoding="utf-8") as file:
    reader = csv.DictReader(file)
    exceeded = []

    for row in reader:
        temperature = float(row["온도"])
        if temperature > THRESHOLD:
            exceeded.append(row)

print(f"기준값({THRESHOLD}도) 초과 기록:")
if exceeded:
    for row in exceeded:
        print(f'{row["시간"]}: {row["온도"]}도')
else:
    print("없음")

print(f"초과 횟수: {len(exceeded)}회")
