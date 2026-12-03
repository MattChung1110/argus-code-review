"""預估檢測要多久:一個步驟一個步驟算,寧可多估、不要少估。

檢測有八個步驟(scan.STAGES)。時間主要花在兩種地方:
  1. 「AI 審查」:和「這次真的要送給 AI 的行數」成正比。檔案沒改、而且上一次是同一種檢測方式與同一個模型時,
     會沿用上次的 AI 結果,幾乎不花時間;換了檢測方式或模型,全部都要重新審查。
  2. 其他七個步驟(規則引擎、資料流、行為比對…):和專案大小有關,同一個專案每次差不多。

預估的做法:
  - 每個步驟分開估,再加起來。檢測完會記下每個步驟實際花的秒數(stageSeconds),下次就用實際的數字。
  - 寧可多估:步驟的時間取最近五次裡偏長的(少於四次取最長的;四次以上取第 75 百分位,不讓單獨一次特別慢的拉高),再加 15%;AI 的速度取量到的偏慢值(第 75 百分位),再加 10%。
    這樣「實際比預估久」的情況很少,而多估的幅度大約在一到三成。
  - 這個專案從來沒有檢測過時,各步驟用實測的「固定 + 每個檔案 + 每千行」估(QUICK_MODEL,R3-2):
    以前只看行數(5 秒 + 每 2,900 行 1 秒),9.6 萬行、601 個檔案的專案估 40 秒,實際要 70–115 秒。
  - 檢測中:做完的步驟用實際時間,正在做的步驟用「預估 − 已經花的」,AI 審查審了一段之後改用這次實際的速度。

都是純函式:資料由呼叫端從資料庫與專案預覽取得。
"""
from __future__ import annotations

AI_MODES = ("standard", "deep", "full")
AI_STAGE = "AI 審查"
STAGES = ["探索檔案", "解析程式", "建立架構圖", "規則引擎檢測", "資料流與資料庫分析", AI_STAGE, "比較差異", "儲存結果"]
# 沒有任何紀錄時用的速度(在這台電腦上量過的專案推出來的):AI 審查每行幾秒
DEFAULT_RATE = {"standard": 0.14, "deep": 0.20, "full": 0.25}
# 這個專案從來沒有檢測過時,AI 審查以外每個步驟幾秒:固定 + 每個檔案 × 檔案數 + 每千行 × 千行數。
# 量法(R8-1 重量,2026-12-02,這台電腦,16 核、16 GB,可用記憶體 2.6–3.3 GB,在保留值上下):和程式一樣,
#   檢測放在另一個行程(spawn + scan_process.child),快速檢測
#     樣本專案 demo_shop:9 個檔案、106 行 → 7.3 / 8.4 秒(規則引擎 5.7–6.5 秒:外部工具啟動,小專案也要)
#     Argus 自己的副本:601 個檔案、96,426 行(Qt 翻譯檔 .ts 不再當成 TypeScript)
#       → 67.9 / 101.2 秒(記憶體夠 / 途中偏低);強制記憶體偏低(省記憶體的方式,一次一個)113.5 / 116.2 秒
#       (規則引擎 52–83、資料流 9–22、解析 2–5、儲存 2.5)
#   R3-2 量到的 326 秒有 170 秒是記憶體偏低時每個檢查點都 gc.collect(8,663 次),R8-1 限速後只剩 0.6 秒。
QUICK_MODEL = {               # 步驟: (固定秒數, 每個檔案, 每千行)
    "探索檔案": (0.3, 0.0003, 0.0),
    "解析程式": (0.0, 0.004, 0.02),
    "建立架構圖": (0.05, 0.0007, 0.0),
    "規則引擎檢測": (4.5, 0.05, 0.25),
    "資料流與資料庫分析": (0.1, 0.01, 0.1),
    "比較差異": (0.05, 0.0002, 0.0),
    "儲存結果": (0.1, 0.004, 0.01),
}
# 其他檢測方式還沒有實測:至少和快速檢測一樣久,也不少於以前依行數的粗估(標準以上會多做很多檢查)
OLD_ROUGH = {"quick": (5, 2900), "dynamic": (10, 600)}
STAGE_MARGIN = 1.15          # 步驟:最近五次偏長的再加 15%
RATE_MARGIN = 1.10           # AI 速度:偏慢值再加 10%
ROUGH_MARGIN = 1.20          # 這個專案沒有紀錄時,步驟的粗估再加 20%(QUICK_MODEL 是實測的,不用再多加)
AI_ROUGH_MARGIN = 1.30       # 這台電腦沒有 AI 紀錄時,AI 速度的粗估再加 30%


def rough_stages(mode: str, files: int, lines: int) -> dict[str, float]:
    """這個專案從來沒有檢測過時,AI 審查以外每個步驟大約幾秒(還沒加寬限)。

    快速檢測直接用 QUICK_MODEL;其他方式取「快速檢測的時間」與「以前依行數的粗估」較長的,照快速檢測各步驟的比例分。
    不知道檔案數時(只有行數),用每個檔案 330 行換算(量過的專案大約如此)。
    """
    if files <= 0:
        files = max(1, round(lines / 330)) if lines else 0
    kloc = lines / 1000
    quick = {name: fixed + per_file * files + per_kloc * kloc for name, (fixed, per_file, per_kloc) in QUICK_MODEL.items()}
    if mode == "quick":
        return quick
    fixed, per_line = OLD_ROUGH.get(mode, (15, 150))
    total = sum(quick.values())
    wanted = max(total, fixed + lines / per_line)
    return {name: seconds * wanted / total for name, seconds in quick.items()}


def base_default(mode: str, lines: int, files: int = 0) -> float:
    """不用 AI 的部分大約幾秒(沒有紀錄時)。"""
    return sum(rough_stages(mode, files, lines).values())


def fresh_lines_of(row: dict) -> int:
    """一次過去的檢測實際送給 AI 審查的行數(沿用上次結果的檔案不算)。

    row:{mode, loc, files, aiRan, aiReviewed(審查到的檔案數), reusedAi(沿用的檔案數)}。
    """
    if row.get("mode") not in AI_MODES or not row.get("aiRan"):
        return 0
    reviewed = row.get("aiReviewed") or row.get("files") or 0
    fresh_files = max(0, reviewed - (row.get("reusedAi") or 0))
    return int(row.get("loc", 0) * fresh_files / max(1, row.get("files") or reviewed or 1))


def _upper(samples: list[float]) -> float:
    """偏慢的那一端:四筆以上取第 75 百分位,不然取最大的。"""
    ordered = sorted(samples)
    if len(ordered) >= 4:
        return ordered[min(len(ordered) - 1, int(round(0.75 * (len(ordered) - 1))))]
    return ordered[-1]


def rate_samples(history: list[dict], mode: str) -> list[float]:
    """過去每一次 AI 審查每行花幾秒。有步驟紀錄的用 AI 審查那一步的時間,沒有的用總時間扣掉其他步驟的粗估。"""
    samples = []
    for row in history:
        fresh = fresh_lines_of(row)
        if row.get("mode") != mode or fresh < 800 or row.get("seconds", 0) <= 0:
            continue
        ai_seconds = (row.get("stages") or {}).get(AI_STAGE)
        if ai_seconds is None:
            ai_seconds = max(0.0, row["seconds"] - base_default(mode, row.get("loc", 0), row.get("files") or 0))
        samples.append(ai_seconds / fresh)
    return samples


def rates(history: list[dict]) -> dict[str, tuple[float, int]]:
    """每種 AI 檢測方式在這台電腦上 AI 審查每行幾秒(偏慢值):{mode: (秒/行, 用了幾次檢測)}。"""
    out = {}
    for mode in AI_MODES:
        samples = rate_samples(history, mode)
        out[mode] = (_upper(samples), len(samples)) if samples else (DEFAULT_RATE[mode] * AI_ROUGH_MARGIN / RATE_MARGIN, 0)
    return out


def fresh_lines_now(mode: str, current: dict[str, tuple[str, int]], previous: dict) -> tuple[int, int, str]:
    """這次要送給 AI 審查的行數。回傳 (要審查的行數, 沿用的行數, 原因)。

    current:{路徑: (內容雜湊, 行數)}。previous:上一次檢測 {mode, aiModel, model(這次會用的模型), aiRan, sha: {路徑: 雜湊}, aiReviewed: [路徑]}。
    和檢測流程(scan.py)用同一個規則:上一次是同一種方式、同一個模型、AI 有跑,而且檔案內容一樣,才沿用。
    """
    total = sum(loc for _, loc in current.values())
    if mode not in AI_MODES:
        return 0, 0, ""
    if not previous:
        return total, 0, "第一次檢測,全部都要送 AI 審查"
    if previous.get("mode") != mode:
        return total, 0, "上一次用的是別的檢測方式,AI 要全部重新審查"
    if not previous.get("aiRan"):
        return total, 0, "上一次沒有跑 AI,這次全部都要審查"
    if previous.get("aiModel") and previous.get("model") and previous["aiModel"] != previous["model"]:
        return total, 0, "換了 AI 模型,全部都要重新審查"
    sha = previous.get("sha", {})
    reviewed = set(previous.get("aiReviewed") or sha)
    reused = sum(loc for path, (digest, loc) in current.items() if sha.get(path) == digest and path in reviewed)
    fresh = total - reused
    if reused == 0:
        return fresh, 0, "所有檔案都改過,全部都要送 AI 審查"
    return fresh, reused, f"{reused:,} 行沒改過,沿用上次的 AI 結果"


def _other_stages(mode: str, lines: int, project_history: list[dict], rate: float,
                  files: int = 0) -> tuple[dict[str, float], str]:
    """AI 審查以外每個步驟預估幾秒。回傳 ({步驟: 秒}, 依據)。"""
    same = [row for row in project_history if row.get("mode") == mode and row.get("seconds", 0) > 0]
    with_stages = [row for row in same if row.get("stages")][-5:]
    if with_stages:
        out = {}
        for name in STAGES:
            if name != AI_STAGE:
                out[name] = max(1.0, _upper([float(row["stages"].get(name, 0.0)) for row in with_stages]) * STAGE_MARGIN)
        return out, f"各步驟依這個專案最近 {len(with_stages)} 次實際花的時間(取偏長的再加 15%)"
    rough = rough_stages(mode, files, lines)
    rough_total = sum(rough.values())
    if same:
        base = _upper([max(3.0, row["seconds"] - rate * fresh_lines_of(row)) for row in same[-5:]]) * STAGE_MARGIN
        return ({name: base * seconds / rough_total for name, seconds in rough.items()},
                "其他步驟依這個專案上次實際花的時間(再加 15%)")
    return ({name: seconds * ROUGH_MARGIN for name, seconds in rough.items()},
            f"其他步驟依檔案數與行數粗估({files:,} 個檔案、{lines:,} 行,再加 20%)" if files
            else "其他步驟依行數粗估(再加 20%)")


def estimate(mode: str, lines: int, fresh: int, history: list[dict], project_history: list[dict],
             reason: str = "", files: int = 0) -> dict:
    """預估這次檢測要多久(寧可多估)。files:這次要檢測的程式檔數(不知道時 0,改用行數換算)。

    回傳 {seconds, stages: {步驟: 秒}, base(AI 以外), ai, rate, basis, measured}。
    """
    rate, samples = rates(history).get(mode, (0.0, 0)) if mode in AI_MODES else (0.0, 0)
    stages, stage_basis = _other_stages(mode, lines, project_history, rate, files)
    ai = 0.0
    if mode in AI_MODES:
        # 就算全部沿用,AI 審查這一步也要讀上次的結果:用過去「幾乎全部沿用」時這一步花的時間
        idle = [float(row["stages"].get(AI_STAGE, 0.0)) for row in project_history
                if row.get("mode") == mode and row.get("stages") and row.get("aiRan") and fresh_lines_of(row) < 200]
        ai = rate * RATE_MARGIN * fresh + (_upper(idle[-5:]) * STAGE_MARGIN if idle else 2.0)
    stages[AI_STAGE] = ai
    ordered = {name: round(stages.get(name, 0.0), 1) for name in STAGES}
    base = sum(v for k, v in ordered.items() if k != AI_STAGE)
    parts = []
    if mode in AI_MODES:
        parts.append(f"AI 要審查 {fresh:,} 行" + (f"({reason})" if reason else ""))
        parts.append(f"速度依這台電腦過去 {samples} 次檢測(取偏慢的再加 10%)" if samples else "還沒有 AI 檢測的紀錄,速度是粗估")
    parts.append(stage_basis)
    return {"seconds": int(round(base + ai)), "stages": ordered, "base": base, "ai": ai, "rate": rate * RATE_MARGIN,
            "basis": ";".join(parts), "reason": reason,
            "measured": "粗估" not in stage_basis and (mode not in AI_MODES or bool(samples))}


def remaining(plan: dict, stage: str, stage_elapsed: float, done_lines: int = 0) -> tuple[float, str]:
    """檢測中還要多久。plan:開始時的預估(estimate 的結果加上 fresh);stage:正在做的步驟;
    stage_elapsed:這個步驟已經做了幾秒;done_lines:AI 已經審查完的行數。

    正在做的步驟:預估 − 已經花的(超過預估時,至少再留預估的一成);後面的步驟用預估的。
    AI 審查審了一段之後,改用這次實際的速度(再加 10%),比開始時的預估準。
    """
    stages = plan.get("stages") or {}
    if stage not in stages:
        return float(plan.get("seconds", 0)), "依開始時的預估"
    names = list(stages)
    later = sum(stages[name] for name in names[names.index(stage) + 1:])
    predicted = stages[stage]
    how = f"正在「{stage}」,後面還有 {len(names) - names.index(stage) - 1} 個步驟"
    if stage == AI_STAGE and plan.get("fresh", 0) > 0:
        fresh, rate = plan["fresh"], plan.get("rate", 0.0)
        left = max(0, fresh - done_lines)
        if done_lines >= 300 and stage_elapsed > 5:
            observed = stage_elapsed / done_lines * RATE_MARGIN
            weight = min(1.0, done_lines / fresh * 2)        # 審得越多,越相信這次實際的速度
            current = (observed * weight + rate * (1 - weight)) * left
            how = f"依這次 AI 審查實際的速度(已審查 {done_lines:,} / {fresh:,} 行)"
        else:
            current = max(rate * left, predicted - stage_elapsed)
            how = f"AI 審查中(已審查 {done_lines:,} / {fresh:,} 行)"
        return max(current, predicted * 0.03) + later, how
    current = predicted - stage_elapsed
    if current < predicted * 0.1:
        current = max(1.0, predicted * 0.1)                  # 比預估久:不要顯示 0,留一成
    return current + later, how
