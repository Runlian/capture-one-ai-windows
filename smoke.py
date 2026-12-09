"""Capture One AI Windows 16.9.2 冒烟测试小助手。

为什么需要它：Windows PowerShell 处理 CLI 输出的长 JSON 时会损坏内容
（ConvertFrom-Json 报 Invalid control character），本脚本全程用 Python
跑 CLI、解析 JSON，不经过 PowerShell 的文本管道。

用法（在仓库根目录，PowerShell 7 里）：
  .\\.venv\\Scripts\\python.exe smoke.py read
  .\\.venv\\Scripts\\python.exe smoke.py preview [native|mask]
  .\\.venv\\Scripts\\python.exe smoke.py clone
  .\\.venv\\Scripts\\python.exe smoke.py expose [0.2]
  .\\.venv\\Scripts\\python.exe smoke.py restore
  .\\.venv\\Scripts\\python.exe smoke.py curves
  .\\.venv\\Scripts\\python.exe smoke.py levels
  .\\.venv\\Scripts\\python.exe smoke.py mixer
  .\\.venv\\Scripts\\python.exe smoke.py mask subject|background
  .\\.venv\\Scripts\\python.exe smoke.py clarity         # 清晰度/结构/去雾（experimental）
  .\\.venv\\Scripts\\python.exe smoke.py ranges          # 第二阶段探针：12 个新修图属性的真实范围，只读
  .\\.venv\\Scripts\\python.exe smoke.py stage2          # 第二阶段修图字段（experimental）：读 10 个现值，写 AI 降噪验证后恢复
  .\\.venv\\Scripts\\python.exe smoke.py strayhair status|set|clear|write  # 杂发探针：查保护遮罩与内外量量程；set 指定保护遮罩；write 内毛写测试
  .\\.venv\\Scripts\\python.exe smoke.py faces detect|layers|write  # 按人精修探针：检出人脸；列出每张脸的修图层；write 第一层肤色均匀写测试
  .\\.venv\\Scripts\\python.exe smoke.py stale          # 第8项：在 C1 里切到另一个复制的测试 Session 后跑，预期被拒绝
  .\\.venv\\Scripts\\python.exe smoke.py context

每个命令开始前都会先重新 read 一次拿新鲜令牌（令牌和那次观察绑定，
不能跨命令复用）。请求和响应都以原始字节保存为 JSON 文件
（read.json、preview.json、clone.json……），方便检查。
"""
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = os.environ.get("C1SMOKE_PY") or str(ROOT / ".venv" / "Scripts" / "python.exe")
REQ_FILE = ROOT / "smoke-req.json"
STATE_FILE = ROOT / "smoke-state.json"


def call(cmd, req=None, out=None):
    """跑一次 CLI：python -m c1ai <cmd> --file smoke-req.json。
    返回解析后的 dict；失败时打印诊断并退出。"""
    args = [PY, "-m", "c1ai", cmd]
    if req is not None:
        REQ_FILE.write_text(json.dumps(req, ensure_ascii=False), encoding="utf-8")
        args += ["--file", str(REQ_FILE)]
    p = subprocess.run(args, cwd=str(ROOT), capture_output=True)
    raw = p.stdout
    if out:
        (ROOT / out).write_bytes(raw)
    if p.returncode != 0 and not raw:
        print("CLI 没有输出，stderr：")
        print(p.stderr.decode("utf-8", "replace")[:2000])
        sys.exit(2)
    try:
        result = json.loads(raw.decode("utf-8"))
    except Exception as e:
        print("CLI 输出不是合法 JSON：", e)
        print("原始输出前 500 字节：", raw[:500])
        sys.exit(2)
    return result


def ok(result, what):
    st = result.get("status")
    print(f"{what}: status={st}")
    if st in ("refused", "outcome_unknown", "partial"):
        print(json.dumps(result, ensure_ascii=False, indent=2)[:3000])
        sys.exit(1)
    return result


def fresh_read(module=None, target=None, fields=None):
    """重新 read 一次拿新鲜令牌，保存为 read.json，返回 observation。"""
    if fields is not None:
        req = {"fields": fields}
    else:
        req = {"module": module} if module else {"fields": []}
    if target is not None:
        req["target"] = target
    obs = ok(call("read", req, "read.json"), f"read({module or fields or 'all'})")
    return obs


def token_target(obs):
    return obs["observation_token"], obs["target"]


def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {}


def save_state(state):
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def cmd_context():
    r = ok(call("context", None, "context.json"), "context")
    b = r.get("bridge", {})
    print("adapter_id:", b.get("adapter_id"))
    print("capture_one_version:", b.get("capture_one_version"))
    print("editing_ready:", r.get("editing_ready"), "reason:", r.get("reason"))
    if r.get("target"):
        print("variant:", r["target"]["variant"]["id"])


def cmd_read():
    obs = fresh_read()
    t = obs["target"]
    print("variant:", t["variant"]["id"])
    print("image:", t["image"]["path"])
    print("document:", t["document"]["path"])
    print("observation_token:", obs["observation_token"][:16] + "…")
    print("values:", json.dumps(obs.get("values", {}), ensure_ascii=False)[:500])


def cmd_preview(kind="native"):
    obs = fresh_read()
    token, target = token_target(obs)
    req = {"kind": kind, "max_size": 1200, "target": target,
           "observation_token": token, "request_id": uuid.uuid4().hex}
    r = ok(call("preview", req, "preview.json"), f"preview(kind={kind})")
    print("path:", r.get("result", {}).get("path"))
    print("preview_id:", r.get("result", {}).get("preview_id"))


def cmd_clone():
    obs = fresh_read()
    token, target = token_target(obs)
    req = {"action": "create_candidate", "target": target,
           "observation_token": token, "request_id": uuid.uuid4().hex}
    r = ok(call("images", req, "clone.json"), "images(create_candidate)")
    new_target = r["after"]["target"]
    print("新变体 UUID:", new_target["variant"]["id"])
    obs2 = fresh_read("exposure", new_target)
    print("当前曝光:", obs2["values"].get("exposure"))


def cmd_expose(delta=0.2):
    obs = fresh_read("exposure")
    token, target = token_target(obs)
    before = obs["values"]["exposure"]
    wanted = round(before + delta, 4)
    rid = uuid.uuid4().hex
    req = {"module": "exposure", "patch": {"exposure": wanted},
           "target": target, "observation_token": token, "request_id": rid}
    ok(call("adjust", req, "exp.json"), f"adjust 曝光 {before} -> {wanted}")
    obs2 = fresh_read("exposure", target)
    after = obs2["values"]["exposure"]
    print(f"曝光：{before} -> {wanted}，回读：{after}，{'一致' if after == wanted else '不一致！'}")
    state = load_state()
    state.update({"exp_before": before, "exp_request_id": rid})
    save_state(state)


def cmd_restore():
    state = load_state()
    if "exp_before" not in state:
        print("没有保存的曝光原值，先跑 smoke.py expose。")
        sys.exit(1)
    before = state["exp_before"]
    obs = fresh_read("exposure")
    token, target = token_target(obs)
    req = {"module": "exposure", "patch": {"exposure": before},
           "target": target, "observation_token": token,
           "request_id": uuid.uuid4().hex}
    ok(call("adjust", req, "exp-restore.json"), f"adjust 曝光恢复为 {before}")
    obs2 = fresh_read("exposure", target)
    print("恢复后回读曝光:", obs2["values"]["exposure"])
    r = call("operations", {"action": "get", "request_id": state["exp_request_id"]},
             "operations-exp.json")
    print("原操作记录 status:", r.get("status"), "->", json.dumps(r, ensure_ascii=False)[:800])


def cmd_curves():
    obs = fresh_read("curves")
    token, target = token_target(obs)
    points = [[0, 0], [0.25, 0.23], [0.7, 0.73], [1, 1]]
    req = {"module": "curves", "patch": {"channel": "luma", "points": points},
           "target": target, "observation_token": token,
           "request_id": uuid.uuid4().hex}
    ok(call("adjust", req, "curves.json"), "adjust 曲线 luma")
    obs2 = fresh_read("curves", target)
    print("回读 curves:", json.dumps(obs2["values"], ensure_ascii=False)[:800])


def cmd_levels():
    obs = fresh_read("levels")
    token, target = token_target(obs)
    req = {"module": "levels", "patch": {"channel": "rgb", "input_black": 5},
           "target": target, "observation_token": token,
           "request_id": uuid.uuid4().hex}
    ok(call("adjust", req, "levels.json"), "adjust 色阶 rgb input_black=5")
    obs2 = fresh_read("levels", target)
    print("回读 levels:", json.dumps(obs2["values"], ensure_ascii=False)[:500])


def cmd_mixer():
    obs = fresh_read("color_mixer")
    token, target = token_target(obs)
    req = {"module": "color_mixer",
           "patch": {"mode": "basic", "color": "yellow", "hue": -8,
                     "saturation": 5, "lightness": -2},
           "target": target, "observation_token": token,
           "request_id": uuid.uuid4().hex}
    ok(call("adjust", req, "mixer.json"), "adjust 混色器 Basic 黄色")
    obs2 = fresh_read("color_mixer", target)
    print("回读 color_mixer:", json.dumps(obs2["values"], ensure_ascii=False)[:800])


def cmd_mask(kind):
    if kind not in ("subject", "background"):
        print("用法：smoke.py mask subject|background")
        sys.exit(1)
    action = "create_subject" if kind == "subject" else "create_background"
    obs = fresh_read("masks")
    token, target = token_target(obs)
    req = {"module": "masks", "patch": {"action": action},
           "target": target, "observation_token": token,
           "request_id": uuid.uuid4().hex}
    ok(call("adjust", req, f"mask-{kind}.json"), f"adjust 蒙版 {action}")
    # 注意：创建蒙版会新建一个图层并把它变成当前图层，目标里的 layer 变了，
    # 所以回读时不能再传旧 target（会报 target_changed），要重新观察当前目标。
    obs2 = fresh_read("masks")
    print("当前目标图层:", obs2["target"].get("layer"))
    token2, target2 = token_target(obs2)
    req2 = {"kind": "mask", "max_size": 1200, "target": target2,
            "observation_token": token2, "request_id": uuid.uuid4().hex}
    r = ok(call("preview", req2, f"mask-{kind}-preview.json"),
           f"preview(kind=mask) {kind}")
    print("灰度蒙版预览 path:", r.get("result", {}).get("path"))


def cmd_clarity():
    """清晰度/结构/去雾（experimental_fields）：读现值 → 清晰度 +10 写 →
    回读核对 → 恢复原值 → 回读核对。写之前先读字段，写之后恢复原值。"""
    import math
    obs = fresh_read(fields=["clarity", "structure", "dehaze"])
    token, target = token_target(obs)
    vals = obs["values"]
    print("现值：", {k: vals.get(k) for k in ("clarity", "structure", "dehaze")})
    before = vals["clarity"]
    wanted = round(before + 10, 1) if before <= 90 else round(before - 10, 1)
    req = {"module": "clarity", "patch": {"clarity": wanted},
           "target": target, "observation_token": token,
           "request_id": uuid.uuid4().hex}
    ok(call("adjust", req, "clarity.json"), f"adjust 清晰度 {before} -> {wanted}")
    obs2 = fresh_read(fields=["clarity", "structure", "dehaze"], target=target)
    after = obs2["values"]["clarity"]
    print(f"清晰度：{before} -> {wanted}，回读：{after}，"
          f"{'一致' if math.isclose(after, wanted, abs_tol=0.001) else '不一致！'}")
    token2, target2 = token_target(obs2)
    req2 = {"module": "clarity", "patch": {"clarity": round(before, 1)},
            "target": target2, "observation_token": token2,
            "request_id": uuid.uuid4().hex}
    ok(call("adjust", req2, "clarity-restore.json"), f"adjust 清晰度恢复为 {before}")
    obs3 = fresh_read(fields=["clarity"], target=target2)
    print("恢复后回读清晰度:", obs3["values"]["clarity"])


STAGE2_FIELDS = ["ai_denoise", "skin_evening", "all_skin_tone_lightness",
                 "face_skin_tone_lightness", "body_skin_evening",
                 "body_skin_tone_lightness", "blemish_removal",
                 "body_skin_evening_texture", "clean_noise",
                 "color_noise_reduction"]


def cmd_stage2():
    """第二阶段修图字段（experimental_fields，模块 retouch）：读 10 个现值 →
    AI 降噪 +10 写 → 回读核对 → 恢复原值 → 回读核对。写之前先读字段，
    写之后恢复原值。只测 AI 降噪一根滑杆，其余 9 个只读现值。"""
    import math
    obs = fresh_read(fields=STAGE2_FIELDS)
    token, target = token_target(obs)
    vals = obs["values"]
    print("现值：", {k: vals.get(k) for k in STAGE2_FIELDS})
    before = vals["ai_denoise"]
    wanted = round(before + 10, 1) if before <= 90 else round(before - 10, 1)
    req = {"module": "retouch", "patch": {"ai_denoise": wanted},
           "target": target, "observation_token": token,
           "request_id": uuid.uuid4().hex}
    ok(call("adjust", req, "stage2.json"), f"adjust AI 降噪 {before} -> {wanted}")
    obs2 = fresh_read(fields=STAGE2_FIELDS, target=target)
    after = obs2["values"]["ai_denoise"]
    print(f"AI 降噪：{before} -> {wanted}，回读：{after}，"
          f"{'一致' if math.isclose(after, wanted, abs_tol=0.001) else '不一致！'}")
    token2, target2 = token_target(obs2)
    req2 = {"module": "retouch", "patch": {"ai_denoise": round(before, 1)},
            "target": target2, "observation_token": token2,
            "request_id": uuid.uuid4().hex}
    ok(call("adjust", req2, "stage2-restore.json"), f"adjust AI 降噪恢复为 {before}")
    obs3 = fresh_read(fields=["ai_denoise"], target=target2)
    print("恢复后回读 AI 降噪:", obs3["values"]["ai_denoise"])


STAGE2_PROPERTIES = ["AIDenoiseAmount", "SkinEveningAmount", "AllSkinToneLightness",
    "FaceSkinToneLightness", "BodySkinEveningAmount", "BodySkinToneLightness",
    "StrayHairRemovalInnerAmount", "StrayHairRemovalOuterAmount",
    "BlemishRemovalAmount", "BodySkinEveningTexture",
    "CleanNoiseAmount", "ColorNoiseReductionAmount"]


def cmd_ranges():
    """第二阶段探针：对 12 个 16.9 新修图属性调 GetPropertyRange，只读，不写任何值。"""
    r = call("ranges", {"properties": STAGE2_PROPERTIES}, "ranges.json")
    if r.get("status") != "ok":
        print("ranges 被拒绝：", json.dumps(r, ensure_ascii=False)[:1000])
        sys.exit(1)
    for name, info in r.get("ranges", {}).items():
        if info.get("available"):
            print(f"{name}: {json.dumps(info.get('members', {}), ensure_ascii=False)}")
        else:
            print(f"{name}: 不可用 — {info.get('error')}")


def cmd_strayhair_write():
    """杂发写测试（experimental_fields，模块 retouch）：读内外量现值 →
    内毛 +10 写 → 回读核对 → 恢复原值 → 回读核对。写之前先清掉保护遮罩
    （界面滑块本来就不需要保护区），只测内毛一根滑杆，外毛只读现值。"""
    import math
    r = call("strayhair", {"action": "clear_mask"}, "strayhair.json")
    if r.get("status") != "ok":
        print("清除保护遮罩被拒绝：", json.dumps(r, ensure_ascii=False)[:1000])
        sys.exit(1)
    print("保护遮罩已清除:", r.get("protection_mask_uuid"))
    obs = fresh_read(fields=STRAYHAIR_FIELDS)
    token, target = token_target(obs)
    vals = obs["values"]
    print("现值：", {k: vals.get(k) for k in STRAYHAIR_FIELDS})
    before = vals["stray_hair_inner"]
    wanted = round(before + 10, 1) if before <= 90 else round(before - 10, 1)
    req = {"module": "retouch", "patch": {"stray_hair_inner": wanted},
           "target": target, "observation_token": token,
           "request_id": uuid.uuid4().hex}
    ok(call("adjust", req, "strayhair-write.json"), f"adjust 内毛 {before} -> {wanted}")
    obs2 = fresh_read(fields=STRAYHAIR_FIELDS, target=target)
    after = obs2["values"]["stray_hair_inner"]
    print(f"内毛：{before} -> {wanted}，回读：{after}，"
          f"{'一致' if math.isclose(after, wanted, abs_tol=0.001) else '不一致！'}")
    token2, target2 = token_target(obs2)
    req2 = {"module": "retouch", "patch": {"stray_hair_inner": round(before, 1)},
            "target": target2, "observation_token": token2,
            "request_id": uuid.uuid4().hex}
    ok(call("adjust", req2, "strayhair-write-restore.json"), f"adjust 内毛恢复为 {before}")
    obs3 = fresh_read(fields=["stray_hair_inner"], target=target2)
    print("恢复后回读内毛:", obs3["values"]["stray_hair_inner"])


STRAYHAIR_FIELDS = ["stray_hair_inner", "stray_hair_outer"]


def cmd_strayhair(action="status"):
    """杂发运行时探针：查当前保护遮罩 + 内外量现值 + 两者量程。
    set：把当前活动图层的遮罩指定为保护遮罩（只写登记过的候选变体，可撤销）；
    clear：清除保护遮罩。set/clear 后立即重读量程，看 GlobalRange 是否从 0-0 变成可用范围。
    write：内毛写测试（先清保护遮罩，写 +10、回读、恢复），见 cmd_strayhair_write。"""
    if action == "write":
        return cmd_strayhair_write()
    if action not in ("status", "set", "clear"):
        print("strayhair 用法：smoke.py strayhair status|set|clear|write")
        sys.exit(1)
    r = call("strayhair", {"action": "set_mask" if action == "set" else "clear_mask" if action == "clear" else "status"}, "strayhair.json")
    if r.get("status") != "ok":
        print("strayhair 被拒绝：", json.dumps(r, ensure_ascii=False)[:1000])
        sys.exit(1)
    print("保护遮罩:", r.get("protection_mask_uuid"))
    print("活动图层:", r.get("active_layer"))
    print("当前值:", json.dumps(r.get("values", {}), ensure_ascii=False))
    for name, info in r.get("ranges", {}).items():
        if info.get("available"):
            print(f"{name}: {json.dumps(info.get('members', {}), ensure_ascii=False)}")
        else:
            print(f"{name}: 不可用 — {info.get('error')}")


def cmd_faces(action="detect"):
    """按人精修运行时探针：detect 检出人脸（三种入口各试一次，逐个隔离报错）；
    layers 列出每张脸的修图层（row_id + 脸 + 关键量）；write 写测试——取第一层，
    肤色均匀 +10 写、回读、恢复。只在登记过的候选变体上写。"""
    import math
    if action == "write":
        return cmd_faces_write()
    if action not in ("detect", "layers"):
        print("faces 用法：smoke.py faces detect|layers|write")
        sys.exit(1)
    r = call("faces", {"action": action}, f"faces-{action}.json")
    if r.get("status") != "ok":
        print("faces 被拒绝：", json.dumps(r, ensure_ascii=False)[:1000])
        sys.exit(1)
    if action == "detect":
        for att in r.get("attempts", []):
            if att.get("available"):
                print(f"{att['attempt']}: 检出 {att['count']} 张脸")
                for f in att.get("faces", []):
                    members = f.get("members", {})
                    interesting = {k: v for k, v in members.items()
                                   if k not in ("IsEmpty",) and v not in (None, "", "0")}
                    print(f"  脸 {f['index']} [{f.get('type')}]: {json.dumps(interesting, ensure_ascii=False)[:400]}")
            else:
                print(f"{att['attempt']}: 不可用 — {att.get('error')}")
    else:
        print(f"修图层 {r.get('count')} 个：")
        for layer in r.get("layers", []):
            print(f"  row_id={layer.get('row_id')} 脸={layer.get('face_string') or layer.get('face_type')}")
            print(f"    值: {json.dumps(layer.get('values', {}), ensure_ascii=False)}")


def cmd_faces_write():
    """按人写测试：取第一张脸的修图层，肤色均匀 +10 写、回读、恢复。"""
    import math
    r = call("faces", {"action": "layers"}, "faces-layers.json")
    if r.get("status") != "ok" or not r.get("layers"):
        print("没有修图层，写测试做不了：", json.dumps(r, ensure_ascii=False)[:500])
        sys.exit(1)
    layer = r["layers"][0]
    row_id = layer["row_id"]
    before = layer["values"]["skin_evening"]
    base = 0 if before is None else before
    wanted = round(base + 10, 1) if base <= 90 else round(base - 10, 1)
    w = call("faces", {"action": "write", "row_id": row_id, "field": "skin_evening", "value": wanted}, "faces-write.json")
    if w.get("status") != "ok":
        print("faces 写被拒绝：", json.dumps(w, ensure_ascii=False)[:1000])
        sys.exit(1)
    after = w["readback"]["values"]["skin_evening"]
    print(f"脸 {row_id} 肤色均匀：{before} -> {wanted}，回读：{after}，"
          f"{'一致' if after is not None and math.isclose(after, wanted, abs_tol=0.001) else '不一致！'}")
    w2 = call("faces", {"action": "write", "row_id": row_id, "field": "skin_evening",
               "value": None if before is None else round(before, 1)}, "faces-write-restore.json")
    if w2.get("status") != "ok":
        print("faces 恢复被拒绝：", json.dumps(w2, ensure_ascii=False)[:1000])
        sys.exit(1)
    print("恢复后回读肤色均匀:", w2["readback"]["values"]["skin_evening"])


def cmd_stale():
    """第 8 项：用 read.json 里保存的旧 Session target/token 试写一次。
    预期被拒绝（target_changed / session_changed）。先在 C1 里切到另一个
    复制的测试 Session，再跑这条；跑完切回原 Session，重新 read 再写。"""
    if not (ROOT / "read.json").exists():
        print("没有 read.json，先在原 Session 里跑 smoke.py read。")
        sys.exit(1)
    obs = json.loads((ROOT / "read.json").read_text(encoding="utf-8"))
    token, target = token_target(obs)
    req = {"module": "exposure", "patch": {"exposure": 0.1},
           "target": target, "observation_token": token,
           "request_id": uuid.uuid4().hex}
    r = call("adjust", req, "stale.json")
    if r.get("status") == "refused":
        print("如预期被拒绝：", r.get("error", {}).get("code"),
              "-", r.get("error", {}).get("message"))
    else:
        print("注意：旧凭据居然写成功了！第 8 项失败：",
              json.dumps(r, ensure_ascii=False)[:1000])
        sys.exit(1)


COMMANDS = {
    "context": lambda a: cmd_context(),
    "read": lambda a: cmd_read(),
    "preview": lambda a: cmd_preview(a[0] if a else "native"),
    "clone": lambda a: cmd_clone(),
    "expose": lambda a: cmd_expose(float(a[0]) if a else 0.2),
    "restore": lambda a: cmd_restore(),
    "curves": lambda a: cmd_curves(),
    "levels": lambda a: cmd_levels(),
    "mixer": lambda a: cmd_mixer(),
    "mask": lambda a: cmd_mask(a[0] if a else ""),
    "clarity": lambda a: cmd_clarity(),
    "ranges": lambda a: cmd_ranges(),
    "stage2": lambda a: cmd_stage2(),
    "strayhair": lambda a: cmd_strayhair(a[0] if a else "status"),
    "faces": lambda a: cmd_faces(a[0] if a else "detect"),
    "stale": lambda a: cmd_stale(),
}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        print("可用命令：", ", ".join(COMMANDS))
        sys.exit(1)
    COMMANDS[sys.argv[1]](sys.argv[2:])
