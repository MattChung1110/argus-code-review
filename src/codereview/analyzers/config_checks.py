"""設定與部署檔的基本檢查:Dockerfile、Docker Compose、Kubernetes、GitHub Actions、Terraform、.env。

逐行比對最常見的危險設定。這是基本檢查,不能取代 Checkov、Trivy 這類專門工具。
"""
from __future__ import annotations

import re

from codereview.models import Finding, Severity

KINDS = ("dockerfile", "compose", "kubernetes", "actions", "terraform", "env")
KIND_LABELS = {"dockerfile": "Dockerfile", "compose": "Docker Compose", "kubernetes": "Kubernetes",
               "actions": "GitHub Actions", "terraform": "Terraform", "env": ".env"}
_SECRET_NAME = r"\w*(?:PASSWORD|PASSWD|SECRET|TOKEN|API_?KEY|ACCESS_?KEY|PRIVATE_?KEY)\w*"


def kind_of(path: str, language: str, text: str) -> str:
    """這個檔案屬於哪一種設定檔;不是設定檔回傳空字串。"""
    name = path.rsplit("/", 1)[-1].lower()
    if language == "dockerfile":
        return "dockerfile"
    if language == "terraform":
        return "terraform"
    if language == "env":
        return "env"
    if language != "yaml":
        return ""
    if ".github/workflows/" in f"/{path}".lower():
        return "actions"
    if name.startswith(("docker-compose", "compose")) or re.search(r"^services:\s*$", text, re.M):
        return "compose"
    if re.search(r"^apiVersion:", text, re.M) and re.search(r"^kind:", text, re.M):
        return "kubernetes"
    return ""


def _finding(rule: str, severity: Severity, title: str, message: str, risk: str, suggestion: str,
             path: str, line: int, snippet: str, cwe: str = "") -> Finding:
    return Finding(rule_id=rule, source="config", category="security", severity=severity, title=title,
                   message=message, risk=risk, suggestion=suggestion, cwe=cwe, file_path=path,
                   line_start=line, line_end=line, snippet=snippet.strip()[:200])


# (規則, 嚴重度, 樣式, 標題, 風險, 建議, CWE)
_LINE_RULES = {
    "dockerfile": [
        ("CFG-DOCKER-LATEST", Severity.LOW, re.compile(r"(?i)^\s*FROM\s+(?!scratch\b)(?:[^\s:@]+(?::latest)?)(?:\s+AS\s+\S+)?\s*$"),
         "基底映像檔沒有指定版本", "沒有版本或用 latest 時,每次建置可能拿到不同的映像檔,行為無法重現,也可能突然帶進漏洞。",
         "指定明確的版本標籤,最好再加上摘要(@sha256:…)。", ""),
        ("CFG-DOCKER-PIPE", Severity.MEDIUM, re.compile(r"(?i)\b(?:curl|wget)\b[^|]*\|\s*(?:sudo\s+)?(?:ba)?sh\b"),
         "下載指令稿後直接執行", "下載來源被竄改時,惡意指令稿會直接在建置過程中執行。",
         "先下載、驗證雜湊值,再執行;或改用套件管理工具安裝。", "CWE-494"),
        ("CFG-DOCKER-ADD", Severity.LOW, re.compile(r"(?i)^\s*ADD\s+https?://"),
         "用 ADD 從網路下載檔案", "ADD 不會驗證下載的內容,也會讓映像檔多一層無法快取的資料。",
         "改用 RUN curl 並驗證雜湊值,或在建置前先把檔案準備好再 COPY。", ""),
        ("CFG-DOCKER-SECRET", Severity.HIGH, re.compile(rf"(?i)^\s*(?:ENV|ARG)\s+{_SECRET_NAME}\s*[= ]\s*\S+"),
         "密碼寫在 Dockerfile 的 ENV 或 ARG", "ENV 與 ARG 的值會留在映像檔的歷史紀錄裡,拿到映像檔的人都看得到。",
         "執行時才用環境變數或密碼管理服務注入,不要寫進映像檔。", "CWE-798"),
        ("CFG-DOCKER-COPYSECRET", Severity.HIGH,
         re.compile(r"(?i)^\s*(?:COPY|ADD)\s[^\n]*?(?:\.env(?![\w.-])|id_rsa|id_ed25519|\.pem\b|\.p12\b|\.aws/|credentials\.json)"),
         "把密碼檔或金鑰複製進映像檔", "複製進去的檔案會留在映像檔的某一層,之後的步驟刪掉也還拿得出來;拿到映像檔的人就拿到這些密碼。",
         "不要複製;建置時需要的用 --mount=type=secret,執行時需要的用環境變數或密碼管理服務。並把這些檔案加進 .dockerignore。", "CWE-522"),
    ],
    "compose": [
        ("CFG-COMPOSE-PRIV", Severity.HIGH, re.compile(r"^\s*privileged:\s*true"),
         "容器以特權模式執行", "特權容器幾乎等於主機上的 root,容器被入侵就等於主機被入侵。",
         "移除 privileged;只用 cap_add 加上真正需要的權限。", "CWE-250"),
        ("CFG-COMPOSE-SOCK", Severity.HIGH, re.compile(r"/var/run/docker\.sock"),
         "把 Docker socket 掛進容器", "能存取 Docker socket 的容器可以啟動任何容器、掛載主機的任何目錄。",
         "不要掛載;真的需要時改用唯讀的代理並限制可用的 API。", "CWE-250"),
        ("CFG-COMPOSE-HOSTNET", Severity.MEDIUM, re.compile(r"^\s*network_mode:\s*[\"']?host"),
         "容器使用主機網路", "容器可以直接存取主機上所有只對本機開放的服務。", "改用自訂網路並只開放需要的連接埠。", ""),
        ("CFG-COMPOSE-DBPORT", Severity.MEDIUM,
         re.compile(r"^\s*-\s*[\"']?(?:0\.0\.0\.0:)?(?:3306|5432|6379|27017|1433|9200|11211|5672|2379):\d+[\"']?\s*$"),
         "資料庫或快取的連接埠開給所有網路介面", "沒有指定 127.0.0.1 時,這個連接埠會開在主機的每一個網路介面;主機有對外的位址時,資料庫就直接暴露在外。",
         "只給其他容器用的話不需要 ports(同一個網路裡用服務名稱就連得到);要從主機連就寫成 \"127.0.0.1:5432:5432\"。", "CWE-668"),
        ("CFG-COMPOSE-SECRET", Severity.HIGH,
         re.compile(rf"(?i)^\s*-?\s*{_SECRET_NAME}\s*[:=]\s*[\"']?(?!\$|\{{|[\"']?\s*$)[^\s\"'#]{{4,}}"),
         "密碼直接寫在 docker-compose 檔裡", "這個檔案通常會進版本控制,看得到檔案的人都拿得到密碼。",
         "改成 ${變數} 由 .env(不要提交)或執行環境提供,或用 secrets:。", "CWE-798"),
    ],
    "kubernetes": [
        ("CFG-K8S-PRIV", Severity.HIGH, re.compile(r"^\s*privileged:\s*true"),
         "Pod 以特權模式執行", "特權容器可以存取節點上的裝置與核心功能,被入侵就等於節點被入侵。",
         "設定 privileged: false,只加上需要的 capabilities。", "CWE-250"),
        ("CFG-K8S-HOST", Severity.MEDIUM, re.compile(r"^\s*host(?:Network|PID|IPC):\s*true"),
         "Pod 共用節點的網路或行程空間", "Pod 可以看到並影響節點上的其他行程與網路流量。", "移除 hostNetwork、hostPID、hostIPC。", ""),
        ("CFG-K8S-ROOT", Severity.MEDIUM, re.compile(r"^\s*(?:runAsUser:\s*0\s*$|runAsNonRoot:\s*false|allowPrivilegeEscalation:\s*true)"),
         "容器以 root 執行或允許提權", "以 root 執行的容器一旦被入侵,攻擊者更容易跳出容器。",
         "設定 runAsNonRoot: true 與 allowPrivilegeEscalation: false。", "CWE-250"),
        ("CFG-K8S-LATEST", Severity.LOW, re.compile(r"^\s*-?\s*image:\s*[\"']?[^\s:\"'@]+(?::latest)?[\"']?\s*$"),
         "映像檔沒有指定版本", "重新部署時可能拿到不同的映像檔,無法確定線上跑的是哪一版。", "指定明確的版本標籤。", ""),
        ("CFG-K8S-HOSTPATH", Severity.MEDIUM, re.compile(r"^\s*-?\s*hostPath:\s*$"),
         "把節點的資料夾掛進 Pod", "Pod 可以讀寫節點上的檔案;掛到 /、/etc、/var/run 這類路徑時,等於拿到整個節點。Pod 換到別的節點時資料也不會跟著走。",
         "改用 PersistentVolumeClaim、configMap 或 emptyDir。", "CWE-668"),
    ],
    "actions": [
        ("CFG-GHA-UNPINNED", Severity.MEDIUM, re.compile(r"^\s*-?\s*uses:\s*[\w.\-]+/[\w.\-/]+@(?:main|master|latest)\s*$"),
         "使用沒有鎖定版本的 action", "這個 action 的作者(或入侵它的人)隨時可以改掉內容,並拿到這個流程的權杖與密碼。",
         "鎖定到版本標籤,第三方的 action 最好鎖到完整的 commit SHA。", "CWE-829"),
        ("CFG-GHA-INJECT", Severity.HIGH, re.compile(r"\$\{\{\s*github\.(?:event\.(?:issue|pull_request|comment|review|head_commit)\.[\w.]*(?:title|body|message|name|ref|label)|head_ref)\s*\}\}"),
         "把使用者可控制的內容直接放進指令", "議題標題、PR 內容、分支名稱都可以由外部的人填寫;直接放進 run 會被當成指令執行。",
         "先放進 env 變數,再在指令裡用 \"$VAR\" 引用。", "CWE-78"),
        ("CFG-GHA-PERM", Severity.MEDIUM, re.compile(r"^\s*permissions:\s*write-all"),
         "流程擁有全部的寫入權限", "任何一個步驟被入侵,都可以改程式碼、發佈版本或改設定。", "只列出需要的權限,其餘設為 read。", "CWE-250"),
    ],
    "terraform": [
        ("CFG-TF-OPEN", Severity.MEDIUM, re.compile(r"cidr_blocks\s*=\s*\[\s*\"0\.0\.0\.0/0\""),
         "對整個網際網路開放", "任何人都可以連到這個連接埠;如果是資料庫或管理介面,很快就會被掃到。",
         "把來源限制在需要的網段。", "CWE-284"),
        ("CFG-TF-PUBLIC", Severity.HIGH, re.compile(r"acl\s*=\s*\"public-read(?:-write)?\"|publicly_accessible\s*=\s*true"),
         "資源設定成公開存取", "儲存桶或資料庫公開之後,裡面的資料任何人都拿得到。", "改成私有,需要對外時用有期限的簽章網址或經過閘道。", "CWE-284"),
        ("CFG-TF-PLAIN", Severity.MEDIUM, re.compile(r"(?:storage_)?encrypted\s*=\s*false|enable_https_traffic_only\s*=\s*false"),
         "沒有加密", "磁碟、快照或連線沒有加密時,備份或流量被取得就等於資料外洩。", "啟用加密。", "CWE-311"),
        ("CFG-TF-WILDCARD", Severity.HIGH, re.compile(r"(?i)\"?\bactions?\"?\s*[=:]\s*\[?\s*\"\*\""),
         "權限政策允許所有的動作", "Action 是 * 的政策等於管理員;拿到這個身分的程式或人可以做任何事,包含刪除資料與建立新的管理員。",
         "只列出真正需要的動作,並把 Resource 限制在需要的資源。", "CWE-269"),
        ("CFG-TF-KEYS", Severity.HIGH,
         re.compile(r"(?i)^\s*(?:access_key|secret_key|password|master_password|token|client_secret)\s*=\s*\"[^\"$]{6,}\""),
         "金鑰或密碼直接寫在 Terraform 檔裡", "這個檔案與狀態檔都會保存這個值;進了版本控制就等於公開。",
         "改用變數(標成 sensitive)並從環境變數或密碼管理服務提供。", "CWE-798"),
    ],
}


def _runs_as_root(lines: list[str]) -> bool:
    """最後一個階段(最後一個 FROM 之後)最後生效的 USER 是不是 root。沒有 USER 也是 root。

    只看整份檔案有沒有出現過一般使用者不夠:多階段建置時前面的階段切過使用者,最後的映像檔仍然可能是 root。
    """
    user = ""
    for line in lines:
        if re.match(r"(?i)\s*FROM\s", line):
            user = ""
        found = re.match(r"(?i)\s*USER\s+(\S+)", line)
        if found:
            user = found.group(1).split(":")[0]
    return user in ("", "root", "0")


def _mask_docker_secret(line: str) -> str:
    """ENV/ARG 那一行:名稱留著,名稱之後的全部換掉。

    只換行尾最後一段的話,行尾有空白、有續行的反斜線、值裡有空白、或同一行有好幾組設定時,密碼都會留在畫面上。
    """
    head = re.match(rf"(?i)^(\s*(?:ENV|ARG)\s+{_SECRET_NAME}\s*[= ]\s*)", line)
    return head.group(1) + "<REDACTED>" if head else "<REDACTED>"


def _env_findings(path: str, lines: list[str]) -> list[Finding]:
    """.env 檔:裡面有看起來是密碼或金鑰的設定時報一個問題(內容遮罩)。"""
    findings: list[Finding] = []
    secrets = [(i, line) for i, line in enumerate(lines, 1)
               if re.match(rf"(?i)^\s*(?:export\s+)?{_SECRET_NAME}\s*=\s*\S{{4,}}", line)
               and not re.search(r"(?i)=\s*[\"']?(?:changeme|your[_-]|example|xxx|<|\$\{)", line)]
    if secrets:
        number, line = secrets[0]
        findings.append(_finding(
            "CFG-ENV-FILE", Severity.MEDIUM, "含有密碼的 .env 檔放在專案資料夾裡",
            f"這個檔案有 {len(secrets)} 個看起來是密碼或金鑰的設定(內容已遮罩)。",
            ".env 很容易被一起提交到版本控制、打包進映像檔或複製給別人,裡面的密碼就跟著外洩。",
            "把 .env 加進 .gitignore,只提交不含真實值的 .env.example;已經提交過的密碼要更換。",
            path, number, line.split("=", 1)[0] + "=<REDACTED>", "CWE-798"))
    return findings


# 「名稱: ${{ ... }}」這種指派(env、with、if)只是把值放進變數,正是這條規則建議的安全寫法。
# 但有幾個鍵的內容會被拿去執行,不能略過:run(shell)、script(actions/github-script 當成 JavaScript 執行)、
# args 與 entrypoint(docker action 的指令)
_SAFE_ASSIGNMENT = re.compile(r"\s*-?\s*(?!(?:run|script|args|entrypoint)\s*:)[\w-]+:\s*\$\{\{[^}]*\}\}\s*$")


def _line_findings(path: str, lines: list[str], kind: str) -> list[Finding]:
    """一行一行比對的規則。註解行不看。"""
    findings: list[Finding] = []
    stages: set[str] = set()                              # Dockerfile 裡前面 FROM … AS 名稱 定義的階段
    for number, line in enumerate(lines, 1):
        if line.lstrip().startswith("#"):
            continue
        for rule, severity, pattern, title, risk, suggestion, cwe in _LINE_RULES[kind]:
            if pattern.search(line):
                if rule == "CFG-DOCKER-LATEST" and _from_stage_or_variable(line, stages):
                    continue
                if rule == "CFG-GHA-INJECT" and _SAFE_ASSIGNMENT.match(line):
                    continue
                if rule == "CFG-COMPOSE-SECRET" and re.search(r"(?i)_(?:FILE|PATH|DIR)\s*[:=]|[:=]\s*[\"']?/", line):
                    continue                  # XXX_PASSWORD_FILE: /run/secrets/… 是指到檔案,不是密碼本身
                shown = _mask_docker_secret(line) if rule == "CFG-DOCKER-SECRET" else \
                    _mask_value(line) if rule in ("CFG-COMPOSE-SECRET", "CFG-TF-KEYS") else line
                findings.append(_finding(rule, severity, title, f"第 {number} 行:{title}。", risk, suggestion,
                                         path, number, shown, cwe))
        if kind == "dockerfile":
            named = re.match(r"(?i)\s*FROM\s+\S+.*?\s+AS\s+(\S+)", line)
            if named:
                stages.add(named.group(1).lower())
    return findings


def _from_stage_or_variable(line: str, stages: set[str]) -> bool:
    """FROM 的對象是前面定義過的階段(FROM build)或 ARG 變數(FROM ${BASE}):版本不在這一行決定。"""
    image = re.match(r"(?i)\s*FROM\s+(?:--\S+\s+)*(\S+)", line)  # argus: ignore[REDOS001] 每一段都被空白隔開,切法只有一種,不會回溯到卡死
    # 只有整個映像檔都是變數(${BASE}、$BASE:tag)才算;${REGISTRY}/node 只有登錄位址是變數,映像檔本身仍然沒有版本
    # 但 $BASE:latest 明確寫了 latest:版本就是在這一行決定的(而且不固定),不能略過
    whole = re.fullmatch(r"\$\{?\w+\}?(?::(\S+))?", image.group(1)) if image else None
    whole_variable = whole is not None and (whole.group(1) or "").lower() != "latest"
    return bool(image) and (whole_variable or image.group(1).lower() in stages)


def _mask_value(line: str) -> str:
    """報出來的那一行把冒號或等號後面的值遮掉。"""
    return re.sub(r"([:=]\s*).*$", r"\1<REDACTED>", line, count=1)


def _kubernetes_env_secrets(path: str, lines: list[str]) -> list[Finding]:
    """env 裡「name: 像密碼的名稱」的下一行是 value: 直接寫的值(不是 valueFrom)。"""
    findings: list[Finding] = []
    for number, line in enumerate(lines[:-1], 1):
        named = re.match(rf"(?i)^\s*-\s*name:\s*[\"']?({_SECRET_NAME})[\"']?\s*$", line)
        value = re.match(r"^\s*value:\s*[\"']?([^\s\"'#]+)", lines[number]) if named else None
        if value and len(value.group(1)) >= 4 and not value.group(1).startswith(("$", "{")):
            findings.append(_finding(
                "CFG-K8S-ENVSECRET", Severity.HIGH, "密碼直接寫在 Pod 的環境變數", f"第 {number + 1} 行:{named.group(1)} 的值直接寫在資源檔裡。",
                "資源檔會進版本控制,能讀這個 Deployment 的人(kubectl describe)也都看得到這個值。",
                "把值放進 Secret,這裡改用 valueFrom.secretKeyRef。", path, number + 1, _mask_value(lines[number]), "CWE-798"))
    return findings


def _dockerfile_root(path: str, text: str, lines: list[str]) -> list[Finding]:
    """最後的映像檔是不是以 root 執行。"""
    findings: list[Finding] = []
    froms = [i for i, line in enumerate(lines, 1) if re.match(r"(?i)\s*FROM(?:\s|$)", line)]
    if not froms or not _runs_as_root(lines):           # 「找有沒有 FROM」與「取最後一個 FROM」用同一個判斷
        return findings
    last_from = froms[-1]
    findings.append(_finding(
        "CFG-DOCKER-ROOT", Severity.MEDIUM, "容器以 root 身分執行", "Dockerfile 沒有用 USER 切換到一般使用者。",
        "程式有漏洞時,攻擊者在容器裡直接就是 root,更容易跳出容器或破壞掛載的資料。",
        "建立一般使用者並在最後加上 USER。", path, last_from, lines[last_from - 1], "CWE-250"))
    return findings


def _kubernetes_limits(path: str, text: str, lines: list[str]) -> list[Finding]:
    """有容器但沒有設定資源上限。"""
    findings: list[Finding] = []
    if not (re.search(r"(?m)^\s*containers:", text) and not re.search(r"(?m)^\s*limits:", text)):
        return findings
    number = next(i for i, line in enumerate(lines, 1) if re.match(r"\s*containers:", line))
    findings.append(_finding(
        "CFG-K8S-LIMITS", Severity.LOW, "容器沒有設定資源上限", "找不到 resources.limits。",
        "一個容器失控就可以吃光節點的 CPU 與記憶體,拖垮同一個節點上的其他服務。",
        "替每個容器設定 requests 與 limits。", path, number, lines[number - 1], "CWE-770"))
    return findings


def _kubernetes_file(path: str, text: str, lines: list[str]) -> list[Finding]:
    return _kubernetes_limits(path, text, lines) + _kubernetes_env_secrets(path, lines)


def _actions_pr_target(path: str, text: str, lines: list[str]) -> list[Finding]:
    """pull_request_target 又簽出 PR 的程式碼。"""
    findings: list[Finding] = []
    if not ("pull_request_target" in text and re.search(r"github\.event\.pull_request\.head\.(?:sha|ref)", text)):
        return findings
    number = next(i for i, line in enumerate(lines, 1) if "pull_request_target" in line)
    findings.append(_finding(
        "CFG-GHA-PRTARGET", Severity.HIGH, "pull_request_target 裡簽出並執行 PR 的程式碼",
        "流程用 pull_request_target 觸發,又簽出了 PR 作者的程式碼。",
        "pull_request_target 帶有儲存庫的密碼與寫入權限;執行外部 PR 的程式碼等於把這些交給任何開 PR 的人。",
        "改用 pull_request 觸發;必須用 pull_request_target 時不要簽出或執行 PR 的程式碼。",
        path, number, lines[number - 1], "CWE-829"))
    return findings


_FILE_CHECKS = {"dockerfile": _dockerfile_root, "kubernetes": _kubernetes_file, "actions": _actions_pr_target}


def _file_findings(path: str, text: str, lines: list[str], kind: str) -> list[Finding]:
    """要看整個檔案才知道的規則:少了什麼設定、兩個設定同時出現。每一種設定檔一個函式。"""
    check = _FILE_CHECKS.get(kind)
    return check(path, text, lines) if check else []


def config_findings(path: str, text: str, kind: str) -> list[Finding]:
    if kind not in KINDS:
        return []
    lines = text.splitlines()
    if kind == "env":
        return _env_findings(path, lines)

    return _line_findings(path, lines, kind) + _file_findings(path, text, lines, kind)
