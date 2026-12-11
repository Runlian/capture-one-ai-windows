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
  .\\.venv\\Scripts\\python.exe smoke.py faces detect|layers|write|commit sig|<机制> <字段> <值>  # 按人精修探针：检出人脸；列出每张脸的修图层；write 第一层肤色均匀写测试；commit 试提交机制
  .\\.venv\\Scripts\\python.exe smoke.py smart scan  # Smart Adjustments 探针：扫描 C1 程序集里 Smart/AutoAdjust/MatchLook 相关类型，只读
  .\\.venv\\Scripts\\python.exe smoke.py measure [face]    # 测算探针：整图直方图 → 曝光目标值 + 白平衡方向，只读不写；face 只测脸部区域
  .\\.venv\\Scripts\\python.exe smoke.py stale          # 第8项：在 C1 里切到另一个复制的测试 Session 后跑，预期被拒绝
  .\\.venv\\Scripts\\python.exe smoke.py batch          # 批量精修驱动 v1：当前选中照片克隆 → 全局固定精修（只写全局量，按脸写不进渲染）→ 报告追加到 batch.json；曝光/白平衡不动
  .\\.venv\\Scripts\\python.exe smoke.py retouch <字段> <值>  # 调值试验：当前选中变体（须为克隆/候选）上写一个 retouch 字段，打印 原值 -> 目标，回读；一次只改一项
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


def cmd_faces(action="detect", rest=None):
    """按人精修运行时探针：detect 检出人脸（三种入口各试一次，逐个隔离报错）；
    layers 列出每张脸的修图层（row_id + 脸 + 关键量）；write 写测试——取第一层，
    肤色均匀 +10 写、回读、恢复；commit 提交探针——见 cmd_faces_commit。
    只在登记过的候选变体上写。"""
    import math
    if action == "write":
        return cmd_faces_write()
    if action == "commit":
        return cmd_faces_commit(rest or [])
    if action not in ("detect", "layers"):
        print("faces 用法：smoke.py faces detect|layers|write|commit sig|<机制> <字段> <值>")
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
    # 层可能存在但 RowID 为空（比如重启后 C1 选中的照片变了，或层还没落盘）：
    # 旧写法直接取第一层的 row_id，空值会一路传到引擎前被拒 invalid_row_id，
    # 还看不出当时选的是哪张照片。只挑有可用 row_id 的层，并先打印出来。
    usable = [l for l in r["layers"] if l.get("row_id")]
    if not usable:
        print("修图层都在，但没有可用的 row_id，写测试做不了：",
              json.dumps(r.get("layers"), ensure_ascii=False)[:800])
        sys.exit(1)
    layer = usable[0]
    row_id = layer["row_id"]
    print(f"当前照片变体：{r.get('target', {}).get('variant_uuid')}，"
          f"写脸层 row_id={row_id}（共 {len(r['layers'])} 个层，"
          f"{len(usable)} 个可用）")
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


# 按脸提交探针：脸层字段及范围（与引擎 faceFields 一致）
FACE_COMMIT_FIELDS = {"skin_evening": (0, 100), "skin_evening_texture": (-100, 100),
                      "blemish_removal": (0, 100), "stray_hair_inner": (0, 100),
                      "stray_hair_outer": (0, 100), "face_skin_tone_lightness": (-100, 100)}
FACE_COMMIT_MECHANISMS = ("plain", "setvalue", "grouped", "notify", "both")


def cmd_faces_commit(rest):
    """按脸提交探针：先 sig 看提交相关方法的签名；再用一种机制写一个量。
    故意不恢复——用户要在 C1 界面里看面板值、看画面，才能判断这个机制
    有没有进渲染。只在登记过的候选变体上写（引擎 RequireTarget 会拦原图）。
    用法：smoke.py faces commit sig
          smoke.py faces commit <plain|setvalue|grouped|notify|both> <字段> <值> [row_id]
    row_id 留空写第一张脸；填第二张脸的 row_id 可单独测第二张脸
    （C1 里选第二张脸改的却是第一张脸，桥接能不能直接写第二张脸的层要单独测）。"""
    import math
    if not rest or rest[0] == "sig":
        r = call("faces", {"action": "commit", "mechanism": "sig"}, "faces-commit-sig.json")
        if r.get("status") != "ok":
            print("faces commit sig 被拒绝：", json.dumps(r, ensure_ascii=False)[:1000])
            sys.exit(1)
        print(f"修图层 {r.get('count')} 个，"
              f"{'取第一层 row_id=' + str(r.get('layer_row_id')) + ' 的' if r.get('layer_row_id') else '当前没有脸层，从类型上查'}提交方法签名：")
        for m in r.get("methods", []):
            print(f"  {m.get('method')}:")
            for ov in m.get("overloads", []):
                params = ", ".join(f"{p.get('type')} {p.get('name')}" for p in ov.get("parameters", []))
                print(f"    {'泛型 ' if ov.get('generic') else ''}({params})  [{ov.get('declared_on')}]")
            if not m.get("overloads"):
                print("    （没有这个方法）")
        return
    if len(rest) not in (3, 4) or rest[0] not in FACE_COMMIT_MECHANISMS:
        print("faces commit 用法：smoke.py faces commit sig | <plain|setvalue|grouped|notify|both> <字段> <值> [row_id]")
        sys.exit(1)
    mechanism, field, raw = rest[0], rest[1], rest[2]
    want_row = rest[3] if len(rest) == 4 else None
    if field not in FACE_COMMIT_FIELDS:
        print(f"字段不对：{field}，可用：{', '.join(FACE_COMMIT_FIELDS)}")
        sys.exit(1)
    try:
        value = float(raw)
    except ValueError:
        print(f"值不是数字：{raw}")
        sys.exit(1)
    lo, hi = FACE_COMMIT_FIELDS[field]
    if not lo <= value <= hi:
        print(f"值 {value} 超出 {field} 的范围 {lo}..{hi}")
        sys.exit(1)
    r = call("faces", {"action": "layers"}, "faces-layers.json")
    if r.get("status") != "ok" or not r.get("layers"):
        print("没有修图层，提交探针做不了：", json.dumps(r, ensure_ascii=False)[:500])
        sys.exit(1)
    usable = [l for l in r["layers"] if l.get("row_id")]
    if not usable:
        print("修图层都在，但没有可用的 row_id，提交探针做不了：",
              json.dumps(r.get("layers"), ensure_ascii=False)[:800])
        sys.exit(1)
    if want_row is not None:
        picked = [l for l in usable if str(l.get("row_id")) == str(want_row)]
        if not picked:
            print(f"找不到 row_id={want_row} 的可用脸层，可用的：{[l.get('row_id') for l in usable]}")
            sys.exit(1)
        layer = picked[0]
    else:
        layer = usable[0]
    row_id = layer["row_id"]
    before = layer["values"][field]
    print(f"当前照片变体：{r.get('target', {}).get('variant_uuid')}，"
          f"机制 {mechanism}，写脸层 row_id={row_id}（共 {len(r['layers'])} 个层，"
          f"{len(usable)} 个可用）")
    w = call("faces", {"action": "commit", "mechanism": mechanism, "row_id": row_id,
              "field": field, "value": value}, "faces-commit.json")
    if w.get("status") != "ok":
        print("faces commit 被拒绝：", json.dumps(w, ensure_ascii=False)[:1000])
        sys.exit(1)
    after = w["readback"]["values"][field]
    print(f"[{mechanism}] 脸 {row_id} {field}：{before} -> {value}，回读：{after}，"
          f"{'一致' if after is not None and math.isclose(after, value, abs_tol=0.001) else '不一致！'}")
    for s in w.get("steps", []):
        print(f"  步骤 {s.get('step')}：{'成功' if s.get('ok') else '失败 — ' + str(s.get('error'))}")
    new_row = w["readback"].get("row_id")
    if new_row and str(new_row) != str(row_id):
        print(f"  注意：写完 RowID 变了：{row_id} -> {new_row}（RowID 编辑过就固定；变了可能是换了照片/克隆或重置重建过，认脸按脸的字符串）")
    print("注意：这次不恢复。请在 C1 里看这张脸的面板值和画面，再判断这个机制有没有进渲染。")


def _print_steps(r):
    for s in r.get("steps", []):
        if s.get("ok"):
            extra = f" — {s['result']}" if s.get("result") else ""
            print(f"  步骤 {s.get('step')}：成功{extra}")
        else:
            print(f"  步骤 {s.get('step')}：失败 — {s.get('error')}")


def _print_snapshot(tag, snap):
    if snap:
        lv = snap.get("levels_rgb") or {}
        lv_txt = ""
        if isinstance(lv, dict) and "input_black" in lv:
            lv_txt = (f"，色阶黑 {lv.get('input_black'):.1f}/白 {lv.get('input_white'):.1f}"
                      f"/中间 {lv.get('midtone'):.2f}")
        print(f"  {tag}：曝光 {snap.get('exposure')}，色温 {snap.get('temperature')}K，色相 {snap.get('tint')}，"
              f"对比 {snap.get('contrast')}，亮度 {snap.get('brightness')}，饱和 {snap.get('saturation')}，"
              f"高光 {snap.get('highlight_recovery')}，阴影 {snap.get('shadow_recovery')}，"
              f"白场 {snap.get('white_recovery')}，黑场 {snap.get('black_recovery')}{lv_txt}")


def _print_params(params):
    if params:
        on = [k for k, v in params.items() if v is True]
        print(f"  开着的开关：{', '.join(on) if on else '（全关）'}")


def cmd_smart(args=None):
    """Smart Adjustments 探针：scan 扫类型名；sig 看关键类的构造/签名；
    probe 在当前克隆上试调 Match Look + AutoAdjust（写操作，跑完不恢复，
    用户在 C1 里看画面和面板值判断）。
    用法：smoke.py smart scan | sig | probe"""
    action = args[0] if args else "scan"
    if action not in ("scan", "sig", "probe"):
        print("smart 用法：smoke.py smart scan | sig | probe")
        sys.exit(1)
    r = call("smart", {"action": action}, f"smart-{action}.json")
    if r.get("status") != "ok":
        print(f"smart {action} 被拒绝：", json.dumps(r, ensure_ascii=False)[:1000])
        sys.exit(1)
    if action == "scan":
        print(f"扫了 {r.get('assemblies_scanned')} 个程序集，命中 {r.get('count')} 个类型"
              f"（关键词：{', '.join(r.get('keywords', []))}）：")
        for m in r.get("matches", []):
            print(f"  {m.get('type')} [{m.get('assembly')}]"
                  f"{' 接口' if m.get('is_interface') else ''}{' 抽象' if m.get('is_abstract') else ''}")
            if m.get("base_type"):
                print(f"    基类：{m['base_type']}")
            for meth in m.get("methods", []):
                print(f"    {meth}")
            for prop in m.get("properties", []):
                print(f"    属性 {prop}")
            if m.get("non_public_methods"):
                print(f"    （另有 {m['non_public_methods']} 个非公开方法，未列出）")
        if not r.get("matches"):
            print("  一个都没找到：C1 自带的智能调整不在已加载程序集的公开类型名里，"
                  "这条路要换个找法（比如从界面模型里找 Smart 调整工具的 ViewModel）。")
        return
    if action == "sig":
        for t in r.get("types", []):
            if not t.get("found"):
                print(f"  {t.get('type')}：没找到")
                continue
            s = t["sig"]
            print(f"  {s.get('type')} [{s.get('assembly')}]"
                  f"{' 接口' if s.get('is_interface') else ''}{' 抽象' if s.get('is_abstract') else ''}{' 枚举' if s.get('is_enum') else ''}")
            if s.get("base_type"):
                print(f"    基类：{s['base_type']}")
            for c in s.get("ctors", []):
                print(f"    构造：{c}")
            for meth in s.get("methods", []):
                print(f"    {meth}")
            for prop in s.get("properties", []):
                print(f"    属性 {prop}")
            for ev in s.get("enum_values", []):
                print(f"    枚举值 {ev}")
        for im in r.get("impls", []):
            impls = im.get("implementations", [])
            print(f"  {im.get('interface_name')} 的实现：{', '.join(impls) if impls else '（没找到）'}")
        for sl in r.get("service_locators", []):
            print(f"  服务定位器 {sl.get('type')} [{sl.get('assembly')}]")
            for meth in sl.get("static_methods", []):
                print(f"    {meth}")
        for h in r.get("document_service_hints", []):
            print(f"  文档服务提示：{h}")
        print(f"  当前变体是 IVariant：{r.get('variant_is_ivariant')}")
        for h in r.get("variant_member_hints", []):
            print(f"  变体成员提示：{h}")
        for h in r.get("document_member_hints", []):
            print(f"  文档成员提示：{h}")
        return
    # probe
    _print_steps(r)
    _print_snapshot("改前", r.get("before"))
    _print_snapshot("Match Look 后", r.get("after_matchlook"))
    _print_snapshot("AutoAdjust 后", r.get("after_adjust"))
    _print_snapshot("Helper 计算+应用后", r.get("after_helper"))
    pd = r.get("params_default")
    if pd:
        on = [k for k, v in pd.items() if v is True]
        print(f"  AutoAdjust 默认开：{', '.join(on) if on else '（全关）'}")
    print("注意：这次不恢复。请在 C1 里看这张克隆的画面和面板值，再判断自动调色有没有生效。")


def cmd_autoadjust(args=None):
    """一键自动调色驱动：在当前克隆上跑 AutoAdjustHelper（Create → 按 preset
    配参数 → Calculate → Apply），跑完不恢复，用户在 C1 里看画面。
    用法：smoke.py autoadjust [default|wb|exposure|levels|all]
    default = C1 默认（色阶+HDR+曝光，白平衡不开）；all = 默认+白平衡；
    wb/exposure/levels = 只开那一项。"""
    preset = args[0] if args else "default"
    if preset not in ("default", "wb", "exposure", "levels", "all"):
        print("autoadjust 用法：smoke.py autoadjust [default|wb|exposure|levels|all]")
        sys.exit(1)
    r = call("autoadjust", {"preset": preset}, "autoadjust.json")
    if r.get("status") != "ok":
        print("autoadjust 被拒绝：", json.dumps(r, ensure_ascii=False)[:1000])
        sys.exit(1)
    _print_steps(r)
    _print_snapshot("改前", r.get("before"))
    _print_snapshot("改后", r.get("after"))
    _print_params(r.get("params"))
    print("注意：这次不恢复。请在 C1 里看这张克隆的画面和面板值，再判断自动调色有没有生效。")


# 测算探针：曝光/白平衡目标值（只读，不写任何值）
MEASURE_TARGET_LINEAR_MEDIAN = 0.18  # 目标线性亮度中位：18% 灰
MEASURE_MAX_SHIFT_EV = 1.5           # 单张曝光偏移限幅（EV）
MEASURE_FACE_ROI_FRACTION = 0.5      # 脸部测算只取检出框的中央 50%（鼻/脸颊皮肤）


def _srgb_to_linear(c):
    """sRGB 编码值（0..1）转线性光，供白平衡方向判断用。"""
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def compute_measure_targets(stats, cur_exp, face_mode=False):
    """纯函数：从 analyze_image 的统计量算曝光/白平衡目标。stats 是
    analysis['region']['statistics']，各量是 0..100 的百分比。
    曝光：线性亮度中位 → 目标 18% 灰，EV = log2(目标/现值)，限幅 ±1.5EV，
    再限在曝光字段范围 ±4 内；另给均值版偏移作对照。高光已裁切 ≥5% 时不提亮，
    过半像素接近黑时不压暗。白平衡只给方向（K/色相的数值映射未标定）；
    face_mode 时不给方向——肤色本身偏暖，灰世界不适用，只记录通道均值。"""
    import math
    lin = stats["linear_luminance"]
    pct = lin["percentiles_percent"]
    med = pct["P50"] / 100.0
    mean = lin["mean_percent"] / 100.0
    near_white = lin["near_white_percent"]
    near_black = lin["near_black_percent"]
    shift_med = math.log2(MEASURE_TARGET_LINEAR_MEDIAN / med) if med > 0 else None
    shift_mean = math.log2(MEASURE_TARGET_LINEAR_MEDIAN / mean) if mean > 0 else None
    shift = None
    guard = None
    if shift_med is not None:
        shift = max(-MEASURE_MAX_SHIFT_EV, min(MEASURE_MAX_SHIFT_EV, shift_med))
        if shift > 0 and near_white >= 5:
            shift = 0.0
            guard = "高光已裁切>=5%，不提亮"
        elif shift < 0 and near_black >= 50:
            shift = 0.0
            guard = "过半像素接近黑，不压暗"
    target_exp = None if shift is None else round(max(-4, min(4, cur_exp + shift)), 2)
    r = _srgb_to_linear(stats["red"]["mean_percent"] / 100.0)
    g = _srgb_to_linear(stats["green"]["mean_percent"] / 100.0)
    b = _srgb_to_linear(stats["blue"]["mean_percent"] / 100.0)
    br = b / r if r > 0 else None
    gm = g / ((r + b) / 2) if (r + b) > 0 else None
    if face_mode:
        warm_cool = None
        green_magenta = None
        wb_note = "脸部区域不做灰世界判断（肤色本身偏暖），只记录通道均值"
    else:
        warm_cool = "偏暖，建议降温" if br is not None and br < 0.9 else ("偏冷，建议升温" if br is not None and br > 1.1 else "中性")
        green_magenta = "偏绿，建议加品红" if gm is not None and gm > 1.05 else ("偏品红，建议减品红" if gm is not None and gm < 0.95 else "中性")
        wb_note = None
    return {
        "linear_luminance_median_percent": pct["P50"],
        "linear_luminance_mean_percent": lin["mean_percent"],
        "linear_luminance_p5_p95_percent": [pct["P5"], pct["P95"]],
        "near_black_percent": near_black,
        "near_white_percent": near_white,
        "target_linear_median": MEASURE_TARGET_LINEAR_MEDIAN,
        "exposure_shift_ev_median": None if shift_med is None else round(shift_med, 2),
        "exposure_shift_ev_mean": None if shift_mean is None else round(shift_mean, 2),
        "exposure_shift_ev_applied": None if shift is None else round(shift, 2),
        "exposure_target": target_exp,
        "exposure_guard": guard,
        "channel_means_percent": {k: stats[k]["mean_percent"] for k in ("red", "green", "blue")},
        "blue_red_ratio": None if br is None else round(br, 3),
        "warm_cool": warm_cool,
        "green_magenta_ratio": None if gm is None else round(gm, 3),
        "green_magenta": green_magenta,
        "wb_note": wb_note,
    }


def cmd_measure():
    """测算探针（只读，不写任何值）：读当前曝光/白平衡现值 → analyze_image
    取整图统计 → 算曝光目标值和白平衡方向，打印并存 measure-targets.json。
    在当前选中的照片上跑；先在 C1 里选好一张测试照（克隆或原片都行，只读）。"""
    obs_exp = fresh_read("exposure")
    token, target = token_target(obs_exp)
    cur_exp = obs_exp["values"]["exposure"]
    obs_wb = fresh_read("white_balance", target)
    token, target = token_target(obs_wb)
    cur_temp = obs_wb["values"]["temperature"]
    cur_tint = obs_wb["values"]["tint"]
    print(f"现值：曝光 {cur_exp}，色温 {cur_temp}K，色调 {cur_tint}")
    req = {"action": "refresh", "precision": "exact", "source": "native",
           "analysis_scope": "image", "target": target}
    r = call("analyze_image", req, "measure.json")
    if r.get("status") not in ("ok", "ready"):
        print("analyze_image 被拒绝：", json.dumps(r, ensure_ascii=False)[:1000])
        sys.exit(1)
    stats = (r.get("analysis", {}).get("region", {}) or {}).get("statistics")
    if not stats:
        print("analyze_image 没有返回统计量：", json.dumps(r, ensure_ascii=False)[:1000])
        sys.exit(1)
    out = compute_measure_targets(stats, cur_exp)
    out.update({"current_exposure": cur_exp, "current_temperature": cur_temp,
                "current_tint": cur_tint, "variant": target["variant"]["id"]})
    (ROOT / "measure-targets.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"线性亮度：中位 {out['linear_luminance_median_percent']:.1f}%，"
          f"均值 {out['linear_luminance_mean_percent']:.1f}%，"
          f"P5/P95 {out['linear_luminance_p5_p95_percent'][0]:.1f}/{out['linear_luminance_p5_p95_percent'][1]:.1f}%")
    print(f"接近黑/白：{out['near_black_percent']:.1f}% / {out['near_white_percent']:.1f}%")
    if out["exposure_target"] is None:
        print("曝光：画面太暗，算不出偏移")
    else:
        print(f"曝光：中位算 {out['exposure_shift_ev_median']}EV，均值算 {out['exposure_shift_ev_mean']}EV，"
              f"采用 {out['exposure_shift_ev_applied']}EV → 目标曝光 {out['exposure_target']}"
              + (f"（{out['exposure_guard']}）" if out["exposure_guard"] else ""))
    print(f"通道均值 R/G/B：{out['channel_means_percent']['red']:.1f} / "
          f"{out['channel_means_percent']['green']:.1f} / {out['channel_means_percent']['blue']:.1f}")
    print(f"白平衡：{out['warm_cool']}（蓝/红 {out['blue_red_ratio']}），"
          f"{out['green_magenta']}（绿/品红 {out['green_magenta_ratio']}）——只给方向，K/色相数值未标定")


def _face_box_from_members(members):
    """从 faces detect 的一成员 dump 里取人脸框，返回 (left, top, right, bottom)，归一化 0..1。
    IC_DetectedFace 是左上角 + 宽高（数字）；McFace 的 BoundingBox 是中心 + 宽高
    （字符串 "(X:...; Y:...; Width:...; Height:...)" 或同字段 dict）。取不到返回 None。"""
    import re
    if not isinstance(members, dict):
        return None
    if all(k in members for k in ("faceTopLeftX", "faceTopLeftY", "faceWidth", "faceHeight")):
        try:
            l = float(members["faceTopLeftX"]); t = float(members["faceTopLeftY"])
            w = float(members["faceWidth"]); h = float(members["faceHeight"])
        except (TypeError, ValueError):
            return None
        return (l, t, l + w, t + h)
    box = members.get("BoundingBox")
    cx = cy = w = h = None
    if isinstance(box, dict):
        try:
            cx = float(box["X"]); cy = float(box["Y"]); w = float(box["Width"]); h = float(box["Height"])
        except (KeyError, TypeError, ValueError):
            return None
    elif isinstance(box, str):
        m = re.search(r"X\s*:\s*([0-9.]+)\s*;\s*Y\s*:\s*([0-9.]+)\s*;\s*Width\s*:\s*([0-9.]+)\s*;\s*Height\s*:\s*([0-9.]+)", box)
        if not m:
            return None
        cx, cy, w, h = (float(v) for v in m.groups())
    else:
        return None
    return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


def _largest_face_box(detect_result):
    """从 faces detect 响应里取面积最大的脸框（各检出入口会重复报同一张脸，取最大即可）。
    坐标钳到 [0, 1]。返回 (left, top, right, bottom) 或 None。"""
    best = None
    best_area = 0.0
    for att in detect_result.get("attempts", []):
        if not att.get("available"):
            continue
        for f in att.get("faces", []):
            box = _face_box_from_members(f.get("members", {}))
            if not box:
                continue
            l, t, r, b = (max(0.0, min(1.0, v)) for v in box)
            area = max(0.0, r - l) * max(0.0, b - t)
            if area > best_area:
                best_area = area
                best = (l, t, r, b)
    return best


def _erode_box(box, fraction=0.5):
    """取框的中央 fraction 区域（人脸框含头发和边角背景，中央才是鼻/脸颊皮肤）。
    fraction=0.5 即每边各收进 1/4 框宽。返回 (left, top, right, bottom)。"""
    l, t, r, b = box
    cx = (l + r) / 2
    cy = (t + b) / 2
    w = (r - l) * fraction / 2
    h = (b - t) * fraction / 2
    return (cx - w, cy - h, cx + w, cy + h)


def _face_roi_bright_note(p5):
    """脸部区域很亮时返回一句中性提示（只报亮度事实，不断言是不是人脸）。
    小脸+亮光时最暗 5% 也能超过 50%，这本身不是误检的证据（B 照就是真脸）。"""
    if p5 > 50:
        return f"注意：脸部区域很亮，最暗的 5% 也在 {p5:.1f}%——请看图确认脸部是不是过亮。"
    return None


def cmd_measure_face():
    """测算探针 v2（只读，不写任何值）：先 faces detect 取最大脸的框，
    再 analyze_image 只分析脸部区域，按脸的线性亮度中位算曝光目标。
    整图测算的问题：人物正常、背景过曝时，整图中位量的是背景，会把人物压暗。
    脸框只取中央 50%（鼻/脸颊皮肤），避开头发和边角背景；白平衡在脸部区域
    只记录通道均值，不给方向（肤色本身偏暖，灰世界不适用）。"""
    obs_exp = fresh_read("exposure")
    token, target = token_target(obs_exp)
    cur_exp = obs_exp["values"]["exposure"]
    obs_wb = fresh_read("white_balance", target)
    token, target = token_target(obs_wb)
    cur_temp = obs_wb["values"]["temperature"]
    cur_tint = obs_wb["values"]["tint"]
    print(f"现值：曝光 {cur_exp}，色温 {cur_temp}K，色调 {cur_tint}")
    d = call("faces", {"action": "detect"}, "faces-detect.json")
    if d.get("status") != "ok":
        print("faces detect 被拒绝：", json.dumps(d, ensure_ascii=False)[:1000])
        sys.exit(1)
    roi = _largest_face_box(d)
    if not roi:
        print("没检出人脸，脸部测算做不了：先在 C1 里选一张有人脸的照片。")
        sys.exit(1)
    face_roi = _erode_box(roi, MEASURE_FACE_ROI_FRACTION)
    print(f"检出脸框（归一化）：left={roi[0]:.3f} top={roi[1]:.3f} right={roi[2]:.3f} bottom={roi[3]:.3f}")
    print(f"脸部区域 ROI（中央 {int(MEASURE_FACE_ROI_FRACTION * 100)}%）：left={face_roi[0]:.3f} top={face_roi[1]:.3f} right={face_roi[2]:.3f} bottom={face_roi[3]:.3f}")
    req = {"action": "refresh", "precision": "exact", "source": "native",
           "analysis_scope": "image", "roi": list(face_roi), "target": target}
    r = call("analyze_image", req, "measure-face.json")
    if r.get("status") not in ("ok", "ready"):
        print("analyze_image 被拒绝：", json.dumps(r, ensure_ascii=False)[:1000])
        sys.exit(1)
    stats = (r.get("analysis", {}).get("region", {}) or {}).get("statistics")
    if not stats:
        print("analyze_image 没有返回统计量：", json.dumps(r, ensure_ascii=False)[:1000])
        sys.exit(1)
    out = compute_measure_targets(stats, cur_exp, face_mode=True)
    out.update({"current_exposure": cur_exp, "current_temperature": cur_temp,
                "current_tint": cur_tint, "variant": target["variant"]["id"],
                "detected_box": list(roi), "roi": list(face_roi)})
    # 脸部很亮时（小脸+亮光，最暗 5% 也能超过 50%），只提示亮度事实，
    # 不断言是不是人脸——B 照证明亮脸也会触发这个条件。
    p5 = out["linear_luminance_p5_p95_percent"][0]
    note = _face_roi_bright_note(p5)
    out["roi_very_bright"] = note is not None
    if note:
        print(note)
    (ROOT / "measure-face-targets.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"脸部线性亮度：中位 {out['linear_luminance_median_percent']:.1f}%，"
          f"均值 {out['linear_luminance_mean_percent']:.1f}%，"
          f"P5/P95 {out['linear_luminance_p5_p95_percent'][0]:.1f}/{out['linear_luminance_p5_p95_percent'][1]:.1f}%")
    print(f"接近黑/白：{out['near_black_percent']:.1f}% / {out['near_white_percent']:.1f}%")
    if out["exposure_target"] is None:
        print("曝光：脸部太暗，算不出偏移")
    else:
        print(f"曝光：中位算 {out['exposure_shift_ev_median']}EV，均值算 {out['exposure_shift_ev_mean']}EV，"
              f"采用 {out['exposure_shift_ev_applied']}EV → 目标曝光 {out['exposure_target']}"
              + (f"（{out['exposure_guard']}）" if out["exposure_guard"] else ""))
    print(f"脸部通道均值 R/G/B：{out['channel_means_percent']['red']:.1f} / "
          f"{out['channel_means_percent']['green']:.1f} / {out['channel_means_percent']['blue']:.1f}"
          f"（蓝/红 {out['blue_red_ratio']}，绿/品红 {out['green_magenta_ratio']}，只记录不判断）")


# 批量精修驱动 v1：固定精修值（公开资料 + 官方自然妆配方，待 2–3 张实测）。
# 曝光/白平衡不动，只修下面这些量。AI 降噪只有全局量；肤色纹理只有按脸量，
# 没有变体全局量，所以无脸层回退时纹理写不上。
# 2026-12-09 实测结论：按脸写不进渲染——同一张照片，全局肤色均匀 80 看得见，
# 按脸肤色均匀 80 看不见（界面也不显示，eeb6d6ac 和 23b96ea2 没有区别）。
# 所以驱动只写全局量，不再按脸写；肤色纹理暂无全局量，写不上。
BATCH_GLOBAL_ALWAYS = {"ai_denoise": 50}  # 全局总写：AI 降噪
BATCH_GLOBAL_RETUCH = {"skin_evening": 80, "blemish_removal": 80,  # 全局精修：肤色均匀/祛痘/内外毛
                       "stray_hair_inner": 80, "stray_hair_outer": 100}
# 肤色均匀 80 是用户 2026-12-09 实测“80 以上比较顺”后定的（官方自然妆配方是 40，
# 官方精修配方是 80）；祛痘/杂发 30 仍是起点，干净人像上看不见，得在有瑕疵的照片上试。
# BATCH_FACE（按脸写）已废弃：faces write 能改层对象、回读一致，但 C1 界面和渲染都不认。


def call_soft(cmd, req=None):
    """不退出的 CLI 调用（批量驱动用：单张失败记入报告继续跑，不杀掉整批）。
    返回 (result_dict_or_None, error_str_or_None)。"""
    args = [PY, "-m", "c1ai", cmd]
    if req is not None:
        REQ_FILE.write_text(json.dumps(req, ensure_ascii=False), encoding="utf-8")
        args += ["--file", str(REQ_FILE)]
    try:
        p = subprocess.run(args, cwd=str(ROOT), capture_output=True)
    except Exception as e:
        return None, f"CLI 启动失败：{e}"
    raw = p.stdout
    if not raw:
        return None, "CLI 没有输出：" + p.stderr.decode("utf-8", "replace")[:500]
    try:
        return json.loads(raw.decode("utf-8")), None
    except Exception as e:
        return None, f"CLI 输出不是合法 JSON：{e}"


def read_soft(fields, target=None):
    """不退出的 read：成功返回 observation，失败返回 None。"""
    req = {"fields": fields}
    if target is not None:
        req["target"] = target
    r, err = call_soft("read", req)
    if err or not r or r.get("status") != "ok":
        return None
    return r


def adjust_soft(patch, target):
    """读现值 → 写固定值 → 回读核对（模块 retouch）。返回 (results, all_ok)，
    results 是 {字段: {"before": 现值, "wanted": 目标, "readback": 回读, "ok": 是否一致}}。
    before 必须记下来：回读只证明模型值等于目标，不证明值变过——
    before==wanted 时这次写就是无变化，肉眼看不出区别是正常的。"""
    import math
    fields = list(patch)
    obs = read_soft(fields, target)
    if obs is None:
        return {f: {"before": None, "wanted": v, "readback": None, "ok": False, "error": "read 失败"}
                for f, v in patch.items()}, False
    token, tgt = obs["observation_token"], obs["target"]
    before = obs["values"]
    req = {"module": "retouch", "patch": {f: round(v, 1) for f, v in patch.items()},
           "target": tgt, "observation_token": token, "request_id": uuid.uuid4().hex}
    r, err = call_soft("adjust", req)
    if err or not r or r.get("status") not in ("completed", "control_confirmed"):
        return {f: {"before": before.get(f), "wanted": v, "readback": None, "ok": False,
                    "error": (err or json.dumps((r or {}).get("error", {}), ensure_ascii=False)[:300])}
                for f, v in patch.items()}, False
    obs2 = read_soft(fields, tgt)
    out, all_ok = {}, True
    for f, v in patch.items():
        rb = obs2["values"].get(f) if obs2 else None
        good = rb is not None and math.isclose(rb, v, abs_tol=0.001)
        out[f] = {"before": before.get(f), "wanted": v, "readback": rb, "ok": good}
        all_ok = all_ok and good
    return out, all_ok


def faces_write_soft(row_id, field, value):
    """不退出的 faces write：返回 (readback_or_None, error_str_or_None)。"""
    r, err = call_soft("faces", {"action": "write", "row_id": row_id, "field": field, "value": value})
    if err or not r or r.get("status") != "ok":
        return None, err or json.dumps((r or {}).get("error", {}), ensure_ascii=False)[:300]
    return (r.get("readback") or {}).get("values", {}).get(field), None


def retouch_photo():
    """处理当前选中的一张照片：读原片 → 克隆 → 检出人脸/脸层 →
    全局 AI 降噪 → 有脸层按脸写，无脸层回退全局 → 回读核对。
    返回 (entry, fatal)：entry 记入 batch.json；fatal 为真表示连开始都做不了
    （比如没选中照片），调用方直接退出。单张内的失败只记 entry，不抛错。"""
    import math
    import time
    entry = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "status": "failed"}
    obs = read_soft([])
    if obs is None:
        entry["error"] = "读当前照片失败：先在 C1 里选一张照片"
        return entry, True
    token, target = obs["observation_token"], obs["target"]
    entry["original_variant"] = target["variant"]["id"]
    r, err = call_soft("images", {"action": "create_candidate", "target": target,
                                  "observation_token": token, "request_id": uuid.uuid4().hex})
    if err or not r or r.get("status") not in ("completed", "control_confirmed"):
        entry["error"] = "克隆失败：" + (err or json.dumps((r or {}).get("error", {}), ensure_ascii=False)[:300])
        return entry, False
    clone_target = r["after"]["target"]
    entry["clone_variant"] = clone_target["variant"]["id"]
    # 克隆后当前目标就是克隆，faces 命令（无 target 参数）直接在克隆上跑。
    d, _ = call_soft("faces", {"action": "detect"})
    if d and d.get("status") == "ok":
        entry["faces_detected"] = max([a.get("count", 0) for a in d.get("attempts", []) if a.get("available")] or [0])
    else:
        entry["faces_detected"] = None
    l, _ = call_soft("faces", {"action": "layers"})
    layers = [x for x in (l.get("layers", []) if l and l.get("status") == "ok" else []) if x.get("row_id")]
    entry["layers_total"] = len(l.get("layers", [])) if l and l.get("status") == "ok" else 0
    entry["layers"] = len(layers)
    # 只写全局量：按脸写不进渲染（2026-12-09 实测：同一张照片全局 80 看得见，
    # 按脸 80 看不见，界面也不显示），写了也是白写，还会让人误以为修过了。
    # 脸层数只记在报告里，不决定写哪里；肤色纹理没有全局量，这次写不上。
    entry["path"] = "global"
    entry["faces"] = []
    entry["per_face_skipped"] = "per-face writes do not render in C1 UI/preview (2026-12-09), global used"
    entry["global"], g_ok = adjust_soft({**BATCH_GLOBAL_ALWAYS, **BATCH_GLOBAL_RETUCH}, clone_target)
    entry["status"] = "ok" if g_ok else "partial"
    return entry, False


def load_batch_report():
    p = ROOT / "batch.json"
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("runs"), list):
                return data
        except Exception:
            pass
    return {"driver": "batch-retouch-v1", "runs": []}


# retouch 模块 12 个字段的量程（与 native-profile-16.9.2.json 的 qualified 字段一致）。
RETOUCH_FIELDS = {"ai_denoise": (0, 100), "skin_evening": (0, 100),
                  "all_skin_tone_lightness": (-100, 100), "face_skin_tone_lightness": (-100, 100),
                  "body_skin_evening": (0, 100), "body_skin_tone_lightness": (-100, 100),
                  "blemish_removal": (0, 100), "body_skin_evening_texture": (-100, 100),
                  "clean_noise": (0, 100), "color_noise_reduction": (0, 100),
                  "stray_hair_inner": (0, 100), "stray_hair_outer": (0, 100)}


def cmd_retouch(field, value):
    """调值试验：在当前选中变体上写一个 retouch 字段，打印 原值 -> 目标，回读。
    一次只改一项，看一眼画面就知道这项到底显不显眼。原片会被候选守卫拒绝，
    所以只能写在克隆上；写完不恢复，克隆用完可直接删。"""
    if field not in RETOUCH_FIELDS:
        print(f"未知字段 {field}，可用：{', '.join(sorted(RETOUCH_FIELDS))}")
        sys.exit(1)
    try:
        v = float(value)
    except (TypeError, ValueError):
        print(f"值必须是数字：{value}")
        sys.exit(1)
    lo, hi = RETOUCH_FIELDS[field]
    if not (lo <= v <= hi):
        print(f"{field} 范围 {lo}..{hi}，{v} 超出")
        sys.exit(1)
    results, ok = adjust_soft({field: v}, None)
    r = results[field]
    print(f"{field}：{r.get('before')} -> {r['wanted']}，回读 {r.get('readback')}，"
          f"{'一致' if r['ok'] else '不一致！'}" + (f"（{r['error']}）" if r.get('error') else ""))
    if not ok:
        sys.exit(1)


def cmd_batch():
    """批量精修驱动 v1：一次处理当前选中的一张照片。
    曝光/白平衡不动，只做固定精修；失败记入报告继续。
    多张照片逐张在 C1 里选中再跑，结果都追加到 batch.json。"""
    entry, fatal = retouch_photo()
    report = load_batch_report()
    report["runs"].append(entry)
    (ROOT / "batch.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"原片 {entry.get('original_variant')} → 克隆 {entry.get('clone_variant')}")
    print(f"检出 {entry.get('faces_detected')} 张脸，脸层 {entry.get('layers')} 个（共 {entry.get('layers_total')}），走 {entry.get('path')} 路径")
    for f, v in entry.get("global", {}).items():
        print(f"  全局 {f}：{v.get('before')} -> {v['wanted']}，回读 {v.get('readback')}，{'一致' if v['ok'] else '不一致！'}")
    for face in entry.get("faces", []):
        parts = ", ".join(f"{f} {v.get('before')}->{v['wanted']}" for f, v in face["fields"].items())
        bad = [f for f, v in face["fields"].items() if not v["ok"]]
        print(f"  脸 {face['row_id']}：{parts}，回读{'一致' if not bad else '不一致：' + ','.join(bad)}")
    for f, v in (entry.get("global_fallback") or {}).items():
        print(f"  全局回退 {f}：{v.get('before')} -> {v['wanted']}，回读 {v.get('readback')}，{'一致' if v['ok'] else '不一致！'}")
    print(f"本张状态：{entry['status']}，累计 {len(report['runs'])} 张，报告 batch.json")
    if entry["status"] == "failed":
        print("失败原因：", entry.get("error"))
        sys.exit(1)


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
    "faces": lambda a: cmd_faces(a[0] if a else "detect", a[1:]),
    "smart": lambda a: cmd_smart(a),
    "autoadjust": lambda a: cmd_autoadjust(a),
    "measure": lambda a: cmd_measure_face() if a and a[0] == "face" else cmd_measure(),
    "stale": lambda a: cmd_stale(),
    "batch": lambda a: cmd_batch(),
    "retouch": lambda a: cmd_retouch(a[0] if a else "", a[1] if len(a) > 1 else ""),
}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        print("可用命令：", ", ".join(COMMANDS))
        sys.exit(1)
    COMMANDS[sys.argv[1]](sys.argv[2:])
