# 升级到 Capture One 16.9.2.3976（直接升级，不是补丁）

> 基底：`Runlian/capture-one-ai-windows`，0.4.0a4，commit `c11c677`
> （与 `ggssghatsys-beep/capture-one-ai-windows` 同 commit，代码完全相同）。
> 本树把 16.9.2 支持直接做进了源码里，解压就能装，不用再打任何补丁。

## 改了什么（共 9 个文件 + 2 个新增）

| 文件 | 改动 |
|---|---|
| `config/bridge-compatibility.json` | 新增适配器 `windows-16.9.2.3976-srgb1`，manifest revision 1 → 2；旧的 16.8.6.3784 适配器一个字没动 |
| `config/native-profile-16.9.2.json`（新增） | 16.9.2 档案：10 个已验证字段、6 个已验证模块；清晰度 / 结构 / 去雾在 `experimental_fields`，冒烟通过后转正 |
| `c1ai/contracts.py` | `MODULES` 增加 `"clarity"` 模块（清晰度、结构、去雾） |
| `c1ai/tangent_transport.py` | `PARAMETER_RULES` 增加三项，范围 -100..100，与引擎一致 |
| `c1ai/windows_backend.py` | `FIELD_INFO` 增加三项（清晰度 / 结构 / 去雾） |
| `c1ai/macos_backend.py` | `FIELD_RANGES` 增加三项（否则 Mac 的 capabilities 会 KeyError）；三个字段不进 Mac 的已验证列表，Mac 上读到报未实现，不误报 |
| `scripts/configure.py` | 安装时写本地配置改读 `config/native-profile-16.9.2.json`（原来读的是 16.8.6 的档案） |
| `scripts/package_release.py` | 打包清单里的 Windows 版本改成 16.9.2.3976（macOS 仍是 16.8.6.25，不动） |
| `README.md` | 加了一行 16.9.2 支持说明 |
| `smoke.py`（新增，根目录） | 冒烟测试脚本：context / read / preview / clone / expose / restore / curves / levels / mixer / mask / clarity / stale，写完恢复原值 |

## 没改什么

- **C# 引擎一行没动。** 清晰度三字段引擎本来就有（`Clarity` / `ClarityStructure` / `DehazeAmount`），只接通 Python 侧就够了。
- **16.8.6 适配器保留。** 旧配置还能用；本树的安装程序默认配 16.9.2。
- **项目版本号还是 0.4.0a4。** 没发明新版本号；这是一次社区升级，不是上游发版。
- **第二阶段探针已装进本树。** `ranges` 命令（C# + Python）只读不写，一次读出 12 个 16.9 新修图滑杆的真实范围。装好后在 C1Test 里选中一张照片跑 `.\.venv\Scripts\python.exe smoke.py ranges`，把输出和 `ranges.json` 发回来，范围一到就按清晰度那套把 12 个字段接进桥里。
- **第二阶段 10 个字段已接进本树，2026-12-09 真机冒烟通过，已转正。** 2026-12-09 真机 `ranges` 探针返回的 GlobalRange：AI 降噪 0–100、肤色均匀 0–100、肤色亮度（全部/面部）-100–100、身体肤色均匀 0–100、身体肤色亮度 -100–100、瑕疵去除 0–100、身体肤色纹理 -100–100、纯净降噪 0–100、彩色降噪 0–100。接法和清晰度一样：引擎 Scalars 加 10 行、模块 `retouch`、PARAMETER_RULES / FIELD_INFO / Mac 隔离、profile 的 experimental_fields。`smoke.py stage2` 读 10 个现值、写 AI 降噪验证后恢复。真机验证：克隆 8ba5ed56-b3eb-4ee9-a16a-090a03f8d05f，10 个现值全读出，AI 降噪 50→60 回读 60 一致，恢复 50 回读 50 一致——10 个字段已从 experimental_fields 移到 native_qualified_fields。杂发内外量没接：GlobalRange 是 0–0，只在杂发遮罩图层里起作用，需另做图层流程。LocalRange 全读不到属正常——它只在图层上下文里有意义，不影响全局映射。
- **清晰度三项已转正。** 2026-12-09 真机 `smoke.py clarity`：清晰度 0→10 回读 10 一致，恢复 0 回读 0 一致——clarity/structure/dehaze 已从 experimental_fields 移到 native_qualified_fields，树里 23 个字段全部转正。

## 怎么装（全新目录，别覆盖旧的）

1. 把本树解压到一个**新目录**，例如 `D:\capture-one-ai-windows-16.9.2`。旧的 `D:\capture-one-ai-windows` 留着当退路。
2. 在新目录的 PowerShell 7 里跑 `.\Install.ps1`（建 `.venv`、装依赖、写本地配置）。
3. 用启动器开 C1（更新源已改成自己的仓库，不用再加跳过更新的参数；仓库里没有发布包时检查会直接跳过，用本地这棵树）。

## 怎么验（复制的测试 Session 上跑，别用正式照片）

```powershell
.\.venv\Scripts\python.exe smoke.py context    # 第 1 项：editing_ready 应为 true
.\.venv\Scripts\python.exe smoke.py read
.\.venv\Scripts\python.exe smoke.py preview
.\.venv\Scripts\python.exe smoke.py clone
.\.venv\Scripts\python.exe smoke.py expose 0.2
.\.venv\Scripts\python.exe smoke.py restore
.\.venv\Scripts\python.exe smoke.py curves
.\.venv\Scripts\python.exe smoke.py levels
.\.venv\Scripts\python.exe smoke.py mixer
.\.venv\Scripts\python.exe smoke.py mask subject
.\.venv\Scripts\python.exe smoke.py mask background
.\.venv\Scripts\python.exe smoke.py clarity    # 清晰度 +10 写、回读、恢复
```

第 8 项 `smoke.py stale` 要在 C1 里切到另一个复制的测试 Session 后跑，预期被拒绝；切回原 Session、重新 read 后写应恢复。

**8 项已于 2026-12-09 全部通过**（context、read、preview、clone、曝光写/恢复、曲线/色阶/混色器、遮罩、stale 拒绝 `target_changed`）。适配器 `windows-16.9.2.3976-srgb1` 定级 `bounded_live_verified`（`config/bridge-compatibility.json`）。注意：第一次 stale 曾出现旧凭据写成功，是因为当时 C1 里的选中状态根本没换（仍在 C1Test、06.CR2 [2]），旧凭据不算“旧”；真正切走选中目标后，拒绝如期发生。仍只在复制的测试 Session 上验证，未在正式 Session 上跑过。

## 按人精修运行时探针（进行中，2026-12-09）

v5 报告证实每张脸一个 `ICoreRetouchingLayer`（66 个属性全可读写）。运行时探针是桥里新的 `faces` 命令（`internal/NativeEngine.cs` + `c1ai/contracts.py` + `c1ai/core.py` + `c1ai/windows_backend.py` + `c1ai/__main__.py`，`smoke.py faces detect|layers|write`）：

- `detect`（只读）：三种检出入口各试一次、逐个隔离报错——`FaceDetectionExecutor.GetOrDetectFaces(CoreImage)`、`GetFaces(CoreImage)`、`FaceDetector.GetFaces(CoreImage.Handle)`；每张脸 dump 全部公开属性/字段。
- `layers`（只读）：`GetFaceLayers(variant)` 列出每张脸的修图层（row_id + 脸 + 肤色均匀/祛斑/杂发内外/肤色亮度/透明度）。
- `write`（只写登记过的候选变体）：按 row_id 取一层，写 5 个量之一（肤色均匀、祛斑、杂发内/外 0–100，肤色亮度 -100–100），范围在引擎内校验，写后回读。
- `smoke.py faces write` 做写测试：取第一层，肤色均匀 +10 写、回读、恢复。
- **实测 2026-12-09：`faces detect` 已通。** `FaceDetectionExecutor.GetOrDetectFaces(CoreImage)` 和 `GetFaces(CoreImage)` 各检出 1 张脸（置信度 0.999）：McFace 有 BoundingBox、双眼/鼻/嘴角/头顶坐标；IC_DetectedFace 有 faceTopLeft/宽高、眼鼻嘴坐标、confidence。`FaceDetector.GetFaces(CoreImage.Handle)` 不可用——`CoreImage.Handle` 是 `ImageCoreImage` 对象，不是方法要的 `ImageCoreImageHandle` 类型；前两个入口够用，第三个不用修。`faces layers` 实测 2026-12-09：**0 个层**——`GetFaceLayers` 只返回已建好的修图层，光检出脸不会建层；得先在 C1 界面里打开修饰工具、点那张脸建层（或桥调 `RetouchingMaskCreator.CreateLayersIfNeeded`，其构造和调用签名 v5 没采到，需补探）。在界面建层后 `faces layers` 列出 1 个层（row_id=4，脸的持久化字符串是 19 个分号隔开的数：人脸框、眼鼻嘴坐标、置信度……）；**层上 6 个量全是 null**——新建脸层的量是“未覆盖”，继承变体全局值。`faces write` 第一次被干净拒绝（2026-12-09）："writes require a registered test candidate"——界面里建层的照片是原片，不是登记过的克隆，写保护按设计拒绝，未改动任何东西。正确顺序：先 `smoke.py clone`（克隆当前这张有人脸的照片，克隆应继承脸层），再 `smoke.py faces write`；若克隆没继承层，在克隆上重新建层。克隆实测成功（新变体 `eee2dcff…`，脸层已继承，row_id=6，值仍是 null），但写被拒 `InvalidCastException: Invalid cast from 'System.Double' to 'System.Nullable<System.Single>'`——层属性是可空 Single，`Convert.ChangeType` 不能直接转 Nullable 类型。已修：先转到底层 Single 再由 `SetValue` 装箱（`d28e4be6`，待重跑）。注：写失败报的是 `outcome_unknown`，但转换在 `SetValue` 之前抛，实际没写进去，事后 `layers` 仍显示 null 佐证。**写测试已于 2026-12-09 真机通过：** 脸层 row_id=8，肤色均匀 null→10 回读 10 一致，恢复后回读 null（回到未覆盖）。按人精修的检出、列层、写、回读、恢复全链路已通。另：RowID 不稳定（同一张脸历次是 4、6、8），按脸匹配要用脸的持久化字符串，不要用 RowID。29430b7 的加固（跳过无 row_id 的层、打印变体/层、数字 row_id 归一化）未推，写测试没它也通了，作为健壮性改进随下次推送一起上。

批量设计见 `BATCH-RETUCH.md`。测算探针 `smoke.py measure`（只读）：`analyze_image` 取整图统计，线性亮度中位 → 目标 18% 灰算曝光偏移（限幅 ±1.5EV），通道均值比给白平衡方向（K/色相数值未标定）；纯函数 10 个用例本地通过。真机 3 张：偏移 -0.45/-1.28/-1.5EV（限幅），白平衡三张全报偏绿；**用户看图：人物还好，背景过曝——整图中位量的是背景，目标作废。** v2 `smoke.py measure face`：detect 取最大脸框，只分析脸部 ROI 算曝光，白平衡只记录不判断；框解析 15 个用例本地通过。真机 3 张脸中位 61.1%/90.2%/44.0% 没聚起来，第 2 张框可疑（P5 73.1% 无暗部、蓝>红，像天空不是脸）。v3 只取框中央 50% 并加可疑框报警（P5>50% 时提示核对框位置），待重跑。v3 真机：报警在两张上响了，但用户确认 B 照真实只有一张脸——框就是真脸，脸亮到 90.5% 且偏蓝、看着还好；**固定脸目标值作废**（看着还好的脸 44% 到 90% 都能出现）。P5 报警已改成中性亮度提示。曝光已定：**不动，只做固定精修**（用户 2026-12-09 选定）。批量驱动 v1 `smoke.py batch` 已建：一次处理当前选中照片，克隆 → 全局 AI 降噪 50 → 有脸层按脸写（肤色均匀 80/纹理 50/祛痘 30/内外毛 30），无脸层回退全局，失败记报告继续，结果累计到 batch.json；`faces write` 为此扩展了肤色纹理量；Core `_batch` 未用（Windows 未启用、首败即停、做不了克隆/按脸写）。真机两张都通过（global + per-face，回读全一致），**但用户看图说和原图一样、什么都没变**——回读只证明模型值等于目标，不证明值变过、更不证明画面变了；驱动已改成记 `before` 并打印 `原值 -> 目标，回读`（mock 测试 3 路径通过），诊断下一步是在克隆上跑 `smoke.py expose 1.0` 看曝光是否 visibly 变，分清是值太 subtle 还是 C1 没刷新/渲染没跟上。**诊断结果 2026-12-09：曝光 +1.0 在克隆上 visibly 变亮了——写入和渲染都没问题，固定精修值在干净人像上太淡。** 新调值命令 `smoke.py retouch <字段> <值>`：当前选中克隆上一次只改一项，打印 原值 -> 目标，回读；原片会被候选守卫拒绝。先试大值（比如 `retouch skin_evening 80`）确认精修本身看得见，再往回定自然的固定值。**用户实测 2026-12-09：肤色均匀 80 看得见、80 以上比较顺——固定值肤色均匀已改成 80（按脸和全局回退都改）。** 祛痘/杂发 30 不动，得在有瑕疵的照片上再试。**再测 2026-12-09：eeb6d6ac 和 23b96ea2 没有区别——按脸肤色均匀 80 看不见（全局 80 看得见），界面也不显示。结论：按脸写只改了层对象，没进 C1 界面和渲染用的数据。驱动已改成只写全局量（降噪 50 + 肤色均匀 80 + 祛痘 80 + 外层毛发 80 + 内毛 80），肤色纹理没有全局量、写不上；按脸写复活要另做探针。** 外层毛发 80 用户已验过：效果自然，但去不完（细看后修正了之前“去的还完整”的说法）；祛痘 80 自然；内毛 80 没看出效果（这张照片可能没有内毛，未验证）。桥接无 Smart 智能曝光接口。白平衡标定线索：`WhiteBalanceConverter.WhiteBalanceToTemperatureTint` 是公开静态方法，光源 RGB 到 K/色相是一次直接调用。性别仍无解：C1 程序集里没有 Gender，按人调通之后性别判断另想办法。

## 杂发修图（已完成，2026-12-09）

杂发内外量（`StrayHairRemovalInnerAmount` / `OuterAmount`）是变体上的 float 属性，但没有保护遮罩时量程是 0–0，写不进去；图层上没有杂发属性。v4 探针证实 `IC_RetouchingMaskType` 枚举（14 项：黑眼圈、面部肤色均匀、塑形、祛斑、眼部提亮、牙齿美白、颈部肤色等）里**没有杂发项**，所以 AI 分割入口建不出杂发遮罩。`smoke.py strayhair status|set|clear` 是运行时探针：`status` 只读，查当前保护遮罩、内外量现值和量程；`set` 把当前活动图层的遮罩指定为保护遮罩（只写登记过的候选变体，可撤销），`clear` 清除。实测（2026-12-09）：指定主体遮罩为保护遮罩成功且留存，但量程仍是 0–0。**关键修正：用户确认界面滑块本来就不需要保护区就能调**，所以量程 0–0 不是真正的写门槛。两个字段已按 Stage 2 接法接进桥里（模块 `retouch`，范围 0–100——界面滑块最大值已确认，内外毛均为 0–100），`smoke.py strayhair write` 做写测试：先清保护遮罩，内毛 +10 写、回读、恢复。**写测试已于 2026-12-09 真机通过：内毛 0→10 回读 10 一致，恢复 0 回读 0 一致；外毛只读现值 0。两个字段已毕业到 `native_qualified_fields`（共 25 个），`experimental_fields` 为空。**

## 升级依据（探针结果）

16.9.2 的签名探针（v1–v3b，只读）结论：13/13 关键类型、36/36 引擎成员、16/16 静态调用签名都对得上，没有发现阻断项。`DangerousGetHandle` 走 `SafeHandle` 继承，`ActiveLayer` 已确认，`ProcessingJobTypes` 是嵌套类型探针盲区——后来真实预览跑通，已不是问题。探针报告在原补丁包里，不随本树分发。

## 退路

新目录出问题：关 C1，回旧目录 `D:\capture-one-ai-windows` 跑启动器，本地配置会指回旧树。（旧目录还是指向上游更新源，启动时加跳过更新的参数更稳妥。）
