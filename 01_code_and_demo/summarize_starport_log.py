import json
import sys
from collections import Counter
from pathlib import Path


def summarize_log(json_path: str) -> dict:
    data = json.loads(Path(json_path).read_text(encoding="utf-8"))
    events = data.get("events", [])

    elapsed_list = [e.get("elapsedSec", 0) for e in events if isinstance(e.get("elapsedSec"), (int, float))]
    duration_sec = max(elapsed_list) if elapsed_list else 0

    # 心流版新增事件：construct / voice_command / scene_change / gesture_move / stimulus_gate
    construct_events = [e for e in events if e.get("category") == "construct"]
    construct_by_tool = Counter(e.get("tool", "unknown") for e in construct_events)
    construct_by_method = Counter(e.get("inputMethod", e.get("method", "unknown")) for e in construct_events)
    voice_events = [e for e in events if e.get("category") == "voice_command"]
    voice_handled = sum(1 for e in voice_events if e.get("handled") is True)
    scene_events = [e for e in events if e.get("category") == "scene_change"]
    scene_by_name = Counter(e.get("scene", "unknown") for e in scene_events)
    gesture_events = [e for e in events if e.get("category") == "gesture_move"]
    gate_events = [e for e in events if e.get("category") == "stimulus_gate"]

    chip_events = [e for e in events if e.get("category") == "emotion_chip"]
    chip_by_mood = Counter(e.get("selectedMood", "unknown") for e in chip_events)
    chip_by_input = Counter(e.get("inputMethod", "unknown") for e in chip_events)
    matched_count = sum(1 for e in chip_events if e.get("matched") is True)
    bounce_count = len(chip_events) - matched_count

    pecs_events = [e for e in events if e.get("category") == "pecs_trigger"]
    pecs_by_type = Counter(e.get("type", "unknown") for e in pecs_events)

    slider_events = [e for e in events if e.get("category") == "sensory_slider"]
    slider_changes = [
        {
            "elapsedSec": e.get("elapsedSec", 0),
            "control": e.get("control", "unknown"),
            "value": e.get("value"),
        }
        for e in slider_events
    ]
    settings_opens = sum(1 for e in events if e.get("category") == "settings_panel_opened")

    rapid_bursts = 0
    for i in range(1, len(chip_events)):
        dt = chip_events[i].get("elapsedSec", 0) - chip_events[i - 1].get("elapsedSec", 0)
        if dt <= 2:
            rapid_bursts += 1

    return {
        "sessionId": data.get("sessionId", "unknown"),
        "startedAt": data.get("startedAt", "-"),
        "exportedAt": data.get("exportedAt", "-"),
        "durationSec": duration_sec,
        "totalEvents": len(events),
        "emotionChips": {
            "total": len(chip_events),
            "matched": matched_count,
            "matchRate": round(matched_count / len(chip_events), 3) if chip_events else None,
            "softBounceCount": bounce_count,
            "byMood": dict(chip_by_mood),
            "byInputMethod": dict(chip_by_input),
            "rapidBurstsLe2s": rapid_bursts,
        },
        "pecsTriggers": {
            "total": len(pecs_events),
            "byType": dict(pecs_by_type),
        },
        "sensoryAdjustments": {
            "sliderChanges": len(slider_events),
            "sliderTimeline": slider_changes,
            "settingsPanelOpens": settings_opens,
        },
        "flowMode": {
            "isFlowSession": bool(construct_events),
            "elementsBuilt": len(construct_events),
            "byTool": dict(construct_by_tool),
            "byInputMethod": dict(construct_by_method),
            "voiceCommands": len(voice_events),
            "voiceHandled": voice_handled,
            "sceneChanges": len(scene_events),
            "byScene": dict(scene_by_name),
            "gestureMoves": len(gesture_events),
            "gateActions": len(gate_events),
        },
    }


def build_markdown_report(summary: dict) -> str:
    duration_sec = summary["durationSec"]
    mins, secs = divmod(duration_sec, 60)
    ec = summary["emotionChips"]
    match_rate_str = f"{ec['matchRate'] * 100:.1f}%" if ec["matchRate"] is not None else "无记录"

    pecs_labels = {
        "quiet": "需要安静",
        "pause": "暂停一下",
        "help": "帮帮我",
        "reset": "再玩一次",
    }
    pecs_rows = [
        f"| **{pecs_labels.get(k, k)}** (`{k}`) | {v} 次 | 待人工补充（自发 / 提示 / 误触） |"
        for k, v in summary["pecsTriggers"]["byType"].items()
    ] or ["| 暂无 PECS 触发记录 | 0 次 | - |"]

    mood_labels = {"calm": "平静", "happy": "开心", "sad": "难过", "angry": "生气"}
    mood_str = "、".join(f"{mood_labels.get(k, k)} {v} 次" for k, v in ec["byMood"].items()) or "无"
    input_str = "、".join(f"{k} {v} 次" for k, v in ec["byInputMethod"].items()) or "无"

    slider_labels = {"rainDensity": "光雨密度", "breathScale": "呼吸节奏"}
    slider_rows = [
        f"| {c['elapsedSec']}s | {slider_labels.get(c['control'], c['control'])} | `{c['value']}` |"
        for c in summary["sensoryAdjustments"]["sliderTimeline"]
    ] or ["| - | 本次未调整调音台滑块 | - |"]

    fm = summary["flowMode"]
    if fm["isFlowSession"]:
        tool_labels = {"light": "光", "sound": "声", "motion": "动", "life": "生"}
        tool_str = "、".join(f"{tool_labels.get(k, k)} {v} 件" for k, v in fm["byTool"].items()) or "无"
        method_str = "、".join(f"{k} {v} 次" for k, v in fm["byInputMethod"].items()) or "无"
        scene_labels = {"harbor": "自由星港", "workshop": "想象工坊", "garden": "共鸣花园", "review": "心流回顾"}
        scene_str = "、".join(f"{scene_labels.get(k, k)} {v} 次" for k, v in fm["byScene"].items()) or "无"
        return f"""# 《云端星港 09 号》心流版试用观察复盘报告

> **匿名会话 ID：** `{summary['sessionId']}`  
> **开始时间：** `{summary['startedAt']}` ｜ **导出时间：** `{summary['exportedAt']}`  
> **会话时长：** **{mins} 分 {secs} 秒**（共 {summary['totalEvents']} 条本地事件）

---

## 一、 想象构建概览

| 指标 | 统计值 |
| :--- | :--- |
| 建造元素总数 | {fm['elementsBuilt']} 件 |
| 元素类型分布 | {tool_str} |
| 输入方式分布 | {method_str} |
| 手势拖拽次数 | {fm['gestureMoves']} 次 |
| 语音命令 / 成功执行 | {fm['voiceCommands']} 次 / {fm['voiceHandled']} 次 |
| 场景切换分布 | {scene_str} |

> 说明：心流版不以"情绪识别正确率"为指标。构建行为、停留时长与多模态选择，是照护者观察情绪与投入度的窗口，需结合人工观察解读。

---

## 二、 刺激闸门与安全事件

*   **一键静默 / 闸门操作次数：** {fm['gateActions']} 次
*   **隐藏设置面板打开次数：** {summary['sensoryAdjustments']['settingsPanelOpens']} 次
*   **PECS 需求按钮触发次数：** {summary['pecsTriggers']['total']} 次

| 需求芯片 | 触发次数 | 触发情境（观察员填写） |
| :--- | :--- | :--- |
{chr(10).join(pecs_rows)}

---

## 三、 人工观察与心流复盘（由家长 / 特教老师填写）

*   **感官耐受度评分（0=无，1=偶发，2=多次，3=触发中止）：**
    *   视觉耐受：`[ ]` 0 / 1 / 2 / 3 ｜ 听觉耐受：`[ ]` 0 / 1 / 2 / 3 ｜ 动作节奏：`[ ]` 0 / 1 / 2 / 3 ｜ 撤退信号：`[ ]` 0 / 1 / 2 / 3
*   **孩子自发停留最久的元素类型：** `________________________________________`
*   **进入心流的迹象（专注、放松、主动命名）：** `________________________________________`
*   **下一步参数调整：** `________________________________________`
"""

    return f"""# 《云端星港 09 号》MVP 试用观察复盘报告

> **匿名会话 ID：** `{summary['sessionId']}`  
> **开始时间：** `{summary['startedAt']}` ｜ **导出时间：** `{summary['exportedAt']}`  
> **会话时长：** **{mins} 分 {secs} 秒**（共 {summary['totalEvents']} 条本地事件）

---

## 一、 情绪芯片交互概览

| 指标 | 统计值 |
| :--- | :--- |
| 总交互次数 | {ec['total']} 次 |
| 匹配成功 / 柔和回弹 | {ec['matched']} 次 / {ec['softBounceCount']} 次（匹配率：**{match_rate_str}**） |
| 情绪选择分布 | {mood_str} |
| 交互方式分布 | {input_str} |
| 2 秒内高频连击次数 | {ec['rapidBurstsLe2s']} 次 |

---

## 二、 PECS 快捷栏触发分布

共触发 **{summary['pecsTriggers']['total']} 次** PECS 功能按钮：

| 需求芯片 | 触发次数 | 触发情境（观察员填写） |
| :--- | :--- | :--- |
{chr(10).join(pecs_rows)}

---

## 三、 感官调音台与隐藏设置变化

*   **隐藏设置面板打开次数：** {summary['sensoryAdjustments']['settingsPanelOpens']} 次  
*   **调音台滑块调整次数：** {summary['sensoryAdjustments']['sliderChanges']} 次

| 触发时刻 | 调节项 | 调节后数值 |
| :--- | :--- | :--- |
{chr(10).join(slider_rows)}

---

## 四、 人工观察与感官安全复盘（由家长 / 特教老师填写）

*   **感官耐受度评分（0=无，1=偶发，2=多次，3=触发中止）：**
    *   视觉耐受：`[ ]` 0 / 1 / 2 / 3 ｜ 听觉耐受：`[ ]` 0 / 1 / 2 / 3 ｜ 动作节奏：`[ ]` 0 / 1 / 2 / 3 ｜ 撤退信号：`[ ]` 0 / 1 / 2 / 3
*   **最受接纳的瞬间：** `________________________________________`
*   **下一步参数调整：** `________________________________________`
"""


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python summarize_starport_log.py starport09-log-2026-12-21.json")
        sys.exit(1)

    input_path = Path(sys.argv[1])
    summary = summarize_log(str(input_path))
    report_md = build_markdown_report(summary)

    output_md_path = input_path.with_name(f"{input_path.stem}-report.md")
    output_md_path.write_text(report_md, encoding="utf-8")

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\n已生成 Markdown 复盘报告：{output_md_path}")
