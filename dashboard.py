"""Build a local HTML temperature dashboard (Python standard library only)."""
import argparse
import ast
import csv
import math
from datetime import datetime
from html import escape
from pathlib import Path
import webbrowser

ROOT = Path(__file__).resolve().parent


def read_threshold():
    # Read the existing setting without running checker.py or printing its output.
    tree = ast.parse((ROOT / "checker.py").read_text(encoding="utf-8-sig"))
    for statement in tree.body:
        if isinstance(statement, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "THRESHOLD"
            for target in statement.targets
        ):
            value = ast.literal_eval(statement.value)
            if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                return value
    raise ValueError("checker.py에서 숫자 THRESHOLD를 찾을 수 없습니다.")


def read_records():
    records = []
    with (ROOT / "sensor_log.csv").open(newline="", encoding="utf-8-sig") as file:
        for row in csv.DictReader(file):
            time = row["시간"]
            datetime.strptime(time, "%H:%M")
            temp = float(row["온도"])
            if not math.isfinite(temp):
                raise ValueError("온도 값은 유한한 숫자여야 합니다.")
            records.append((time, temp))
    return sorted(records, key=lambda row: datetime.strptime(row[0], "%H:%M"))


def make_chart(records, threshold):
    if not records:
        return '<p class="empty">표시할 센서 기록이 없습니다.</p>'
    width, height = 900, 320
    left, right, top, bottom = 58, 858, 29, 270
    low = math.floor(min([threshold] + [temp for _, temp in records]) / 5) * 5 - 5
    high = math.ceil(max([threshold] + [temp for _, temp in records]) / 5) * 5 + 5
    minutes = [datetime.strptime(t, "%H:%M").hour * 60 + datetime.strptime(t, "%H:%M").minute for t, _ in records]
    span = max(minutes) - min(minutes)

    def x(i):
        return (left + right) / 2 if not span else left + (minutes[i] - min(minutes)) / span * (right-left)

    def y(temp):
        return bottom - (temp-low) / (high-low) * (bottom-top)

    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="시간별 온도 및 기준값 그래프" xmlns="http://www.w3.org/2000/svg">']
    for n in range(5):
        value = low + (high-low) * n / 4
        yy = y(value)
        parts.append(f'<line data-grid="{n}" x1="{left}" y1="{yy}" x2="{right}" y2="{yy}" stroke="#304257"/>')
        parts.append(f'<text data-grid-label="{n}" x="{left-11}" y="{yy+4}" text-anchor="end" fill="#9eb0c7" font-size="12">{value:g}°</text>')
    yy = y(threshold)
    parts.append(f'<line id="threshold-line" x1="{left}" y1="{yy}" x2="{right}" y2="{yy}" stroke="#fbbf24" stroke-width="2" stroke-dasharray="7 5"/>')
    parts.append(f'<text id="threshold-label" x="{right}" y="{yy-9}" text-anchor="end" fill="#fbbf24" font-size="12">기준값 {threshold:g}°C</text>')
    points = " ".join(f"{x(i):.2f},{y(temp):.2f}" for i, (_, temp) in enumerate(records))
    area = f"{x(0):.2f},{bottom} {points} {x(len(records)-1):.2f},{bottom}"
    parts.append(f'<defs><linearGradient id="area" x2="0" y2="1"><stop stop-color="#38bdf8" stop-opacity=".24"/><stop offset="1" stop-color="#38bdf8" stop-opacity=".01"/></linearGradient></defs><polygon id="temperature-area" points="{area}" fill="url(#area)"/>')
    parts.append(f'<polyline id="temperature-line" points="{points}" fill="none" stroke="#38bdf8" stroke-width="3" stroke-linejoin="round"/>')
    label_every = max(1, math.ceil(len(records) / 10))
    for i, (time, temp) in enumerate(records):
        xx, yy = x(i), y(temp)
        color = "#fb7185" if temp > threshold else "#38bdf8"
        parts.append(f'<circle data-temp="{temp}" cx="{xx}" cy="{yy}" r="5" fill="{color}" stroke="#101e30" stroke-width="2"><title>{escape(time)}: {temp:g}°C</title></circle>')
        if i % label_every == 0 or i == len(records)-1:
            parts.append(f'<text x="{xx}" y="{bottom+24}" text-anchor="middle" fill="#9eb0c7" font-size="12">{escape(time)}</text>')
    return "".join(parts) + "</svg>"


INTERACTIVE_SCRIPT = r'''<script>
"use strict";
const input = document.getElementById("threshold-input");
const originalThreshold = Number(input.dataset.default);
const notice = document.getElementById("threshold-notice");
const statuses = [...document.querySelectorAll(".status[data-temp]")];
const dots = [...document.querySelectorAll("svg circle[data-temp]")];
const temps = dots.map(dot => Number(dot.dataset.temp));

function applyThreshold(threshold) {
    const format = value => Number(value.toPrecision(12)).toString();
    document.getElementById("threshold-value").textContent = format(threshold) + "°C";
    let count = 0;
    for (const status of statuses) {
        const exceeded = Number(status.dataset.temp) > threshold;
        if (exceeded) count++;
        status.textContent = exceeded ? "초과" : "정상";
        status.classList.toggle("over", exceeded);
        status.classList.toggle("ok", !exceeded);
    }
    document.getElementById("exceed-count").textContent = count + "회";
    if (!dots.length) return;
    const low = Math.floor(Math.min(threshold, ...temps) / 5) * 5 - 5;
    const high = Math.ceil(Math.max(threshold, ...temps) / 5) * 5 + 5;
    const y = temp => 270 - (temp-low) / (high-low) * (270-29);
    for (const label of document.querySelectorAll("[data-grid-label]")) {
        const n = Number(label.dataset.gridLabel);
        const value = low + (high-low) * n / 4;
        label.setAttribute("y", y(value)+4);
        label.textContent = format(value) + "°";
    }
    const thresholdLine = document.getElementById("threshold-line");
    thresholdLine.setAttribute("y1", y(threshold));
    thresholdLine.setAttribute("y2", y(threshold));
    const thresholdLabel = document.getElementById("threshold-label");
    thresholdLabel.setAttribute("y", y(threshold)-9);
    thresholdLabel.textContent = "기준값 " + format(threshold) + "°C";
    const points = dots.map(dot => {
        const temp = Number(dot.dataset.temp);
        const yy = y(temp);
        dot.setAttribute("cy", yy);
        dot.setAttribute("fill", temp > threshold ? "#fb7185" : "#38bdf8");
        return dot.getAttribute("cx") + "," + yy;
    });
    document.getElementById("temperature-line").setAttribute("points", points.join(" "));
    const firstX = dots[0].getAttribute("cx");
    const lastX = dots[dots.length-1].getAttribute("cx");
    document.getElementById("temperature-area").setAttribute("points", firstX + ",270 " + points.join(" ") + " " + lastX + ",270");
}
input.addEventListener("input", () => {
    const threshold = input.valueAsNumber;
    if (!Number.isFinite(threshold) || Math.abs(threshold) > 1e9) {
        input.setAttribute("aria-invalid", "true");
        notice.textContent = "유효한 기준값을 입력하세요. 직전 값은 유지됩니다.";
        return;
    }
    input.removeAttribute("aria-invalid");
    applyThreshold(threshold);
    notice.textContent = "현재 화면에 적용되었습니다.";
});
document.getElementById("reset-threshold").addEventListener("click", () => {
    input.value = originalThreshold;
    input.removeAttribute("aria-invalid");
    applyThreshold(originalThreshold);
    notice.textContent = "기본값으로 복원했습니다.";
});
</script>'''


def make_dashboard(records, threshold):
    highest = max(records, key=lambda row: row[1]) if records else None
    count = sum(temp > threshold for _, temp in records)
    highest_value = f"{highest[1]:.1f}°C" if highest else "—"
    highest_time = escape(highest[0]) + " 기록" if highest else "기록 없음"
    rows = []
    for time, temp in records:
        status = "초과" if temp > threshold else "정상"
        css = "over" if temp > threshold else "ok"
        rows.append(f'<tr><td>{escape(time)}</td><td>{temp:.1f}°C</td><td><span class="status {css}" data-temp="{temp}">{status}</span></td></tr>')
    table = "".join(rows) or '<tr><td colspan="3">기록 없음</td></tr>'
    return f"""<!doctype html>
<html lang="ko">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>온도 관제 대시보드</title>
<style>
:root {{color-scheme:dark;font-family:system-ui,-apple-system,"Malgun Gothic",sans-serif;background:#0b1424;color:#edf5ff}}
* {{box-sizing:border-box}} body {{margin:0}} main {{max-width:1080px;margin:auto;padding:44px 24px 56px}}
header {{display:flex;align-items:flex-end;justify-content:space-between;gap:16px;margin-bottom:28px;flex-wrap:wrap}}
h1 {{font-size:clamp(24px,4vw,36px);letter-spacing:-.04em;margin:0 0 8px}} p {{margin:0;color:#9eb0c7;font-size:14px}}
.source {{font-size:12px;color:#9eb0c7;text-align:right}}
.metrics {{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;margin-bottom:22px}}
.metric,.panel {{border:1px solid #263950;background:#111f31;border-radius:16px;padding:24px;box-shadow:0 12px 30px #050a1440}}
.metric h2 {{font-size:14px;font-weight:600;color:#b8c8da;margin:0 0 14px}}
.value {{font-size:clamp(25px,4vw,38px);font-weight:750;line-height:1.2;letter-spacing:-.045em;display:block;margin-bottom:8px}}
.hot {{color:#fb7185}} .threshold {{color:#fbbf24}}
.controls {{display:flex;align-items:center;gap:10px;margin:10px 0;flex-wrap:wrap}} .controls label {{font-size:13px;color:#b8c8da;width:100%}} .controls input {{width:100px;border:1px solid #4b6884;border-radius:7px;background:#0b1424;color:#edf5ff;font:inherit;padding:8px}} .controls input:focus-visible,.controls button:focus-visible {{outline:2px solid #38bdf8;outline-offset:2px}} .controls button {{border:1px solid #4b6884;background:#21364d;color:#edf5ff;border-radius:7px;padding:8px 12px;cursor:pointer;font:inherit;font-size:13px}} .notice {{min-height:18px;font-size:12px;color:#9eb0c7}}
.panel {{margin:0 0 20px}} .panel h2 {{font-size:18px;margin:0 0 8px}}
.chart-header {{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}}
.legend {{display:flex;gap:16px;font-size:12px;color:#b8c8da;flex-wrap:wrap}}
.legend span::before {{content:"";display:inline-block;width:16px;height:3px;background:#38bdf8;vertical-align:middle;margin-right:6px}}
.legend span:nth-child(2)::before {{background:#fbbf24}} .legend span:nth-child(3)::before {{background:#fb7185}}
.chart {{overflow-x:auto;margin-top:20px}} svg {{width:100%;min-width:500px;display:block}}
table {{border-collapse:collapse;width:100%;font-size:14px;margin-top:16px}} th,td {{text-align:left;padding:12px 8px;border-bottom:1px solid #263950}}
th {{font-size:12px;color:#9eb0c7}} tr:last-child td {{border:0}}
.status {{font-size:12px;font-weight:600;padding:4px 9px;border-radius:6px}} .over {{color:#fda4af;background:#4a2639}} .ok {{color:#86efac;background:#174037}}
footer {{font-size:12px;color:#9eb0c7;margin-top:24px}} .empty {{padding:30px}}
@media(max-width:560px) {{main {{padding:25px 14px}}.metrics {{grid-template-columns:1fr;gap:10px}}.metric,.panel {{padding:18px}}.source {{text-align:left}}}}
</style></head>
<body><main>
<header><div><h1>온도 관제 대시보드</h1><p>센서 온도 기록과 기준값 초과 현황</p></div><div class="source">데이터: sensor_log.csv<br>총 {len(records)}개 기록</div></header>
<section class="metrics" aria-label="센서 요약">
<article class="metric"><h2>최고 온도</h2><strong class="value hot">{highest_value}</strong><p>{highest_time}</p></article>
<article class="metric"><h2>기준값</h2><strong class="value threshold" id="threshold-value">{threshold:g}°C</strong><div class="controls"><label for="threshold-input">기준값 변경 (°C)</label><input id="threshold-input" type="number" step="any" value="{threshold:g}" data-default="{threshold:g}" aria-describedby="threshold-notice"><button id="reset-threshold" type="button">초기화</button></div><p id="threshold-notice" class="notice" role="status">기본값: checker.py의 THRESHOLD</p></article>
<article class="metric"><h2>기준 초과 횟수</h2><strong class="value" id="exceed-count" aria-live="polite">{count}회</strong><p>전체 {len(records)}개 기록 중</p></article>
</section>
<section class="panel"><div class="chart-header"><h2>시간별 온도</h2><div class="legend"><span>온도</span><span>기준값</span><span>초과 지점</span></div></div>
<div class="chart">{make_chart(records, threshold)}</div></section>
<section class="panel"><h2>센서 기록</h2><p>기준값보다 높은 기록은 초과로 표시됩니다.</p>
<table><thead><tr><th scope="col">시간</th><th scope="col">온도</th><th scope="col">상태</th></tr></thead><tbody>{table}</tbody></table></section>
<footer>현재 CSV 파일을 기반으로 생성한 화면입니다. 기준값 변경은 화면에만 적용되며 checker.py는 수정하지 않습니다. 데이터가 변경되면 dashboard.py를 다시 실행하세요.</footer>
</main>{INTERACTIVE_SCRIPT}</body></html>"""


def main():
    parser = argparse.ArgumentParser(description="온도 관제 대시보드 생성")
    parser.add_argument("--no-open", action="store_true", help="브라우저를 자동으로 열지 않음")
    args = parser.parse_args()
    output = ROOT / "temperature_dashboard.html"
    try:
        output.write_text(make_dashboard(read_records(), read_threshold()), encoding="utf-8")
    except (OSError, ValueError, KeyError, SyntaxError) as error:
        parser.exit(1, f"대시보드를 생성할 수 없습니다: {error}\n")
    print(f"대시보드 생성 완료: {output}")
    if not args.no_open:
        webbrowser.open(output.as_uri())


if __name__ == "__main__":
    main()
