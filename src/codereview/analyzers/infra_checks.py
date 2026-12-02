"""部署設定的範圍(第 22 代):Helm、Ansible、Nginx、CloudFormation,以及 Kubernetes 再多幾條。

  HELM001  values.yaml:容器用特權模式、以 root 執行、共用節點網路
  HELM002  values.yaml:映像檔沒有固定版本(tag 是 latest 或空的)
  ANS001   Ansible:shell / command 直接插入變數,沒有 | quote
  ANS002   Ansible:關掉憑證驗證(validate_certs: no)
  ANS003   Ansible:檔案權限開成 0777、0666
  ANS004   Ansible:處理密碼的工作沒有 no_log(密碼會印在執行紀錄裡)
  NGX001   Nginx:列出目錄(autoindex on)
  NGX002   Nginx:舊的 TLS 版本(SSLv3、TLSv1、TLSv1.1)
  NGX003   Nginx:location 沒有結尾的 / 卻用 alias(可以用 ../ 讀到上一層,off-by-slash)
  NGX004   Nginx:允許所有網站跨來源存取(Access-Control-Allow-Origin *)
  CFN001   CloudFormation:S3 儲存桶公開
  CFN002   CloudFormation:SSH、RDP、資料庫的連接埠對整個網際網路開放
  CFN003   CloudFormation:資料庫可以從網際網路連線、或沒有加密
  CFN004   CloudFormation:權限政策允許所有動作在所有資源上
  K8S001   Kubernetes:容器加了 SYS_ADMIN、NET_ADMIN 或 ALL 的權限
  K8S002   Kubernetes:沒有設定 allowPrivilegeEscalation: false(在有 securityContext 的容器上)

都是逐行或逐段比對的樣式:不執行任何東西、不解析 YAML(大型檔案與惡意檔案都不會拖住)。
"""
from __future__ import annotations

import re

from codereview.models import Finding, Severity

RULES = {
    "HELM001": (Severity.HIGH, "Helm 的設定讓容器有節點的權限", "CWE-250",
                "特權模式、root、共用節點網路的容器被攻破時,攻擊者可以控制整台節點。", "values.yaml 裡改成 privileged: false、runAsNonRoot: true,不要 hostNetwork。"),
    "HELM002": (Severity.LOW, "Helm 的映像檔沒有固定版本", "CWE-1104",
                "每次部署可能拿到不同的映像檔,出問題時也不知道跑的是哪一版。", "tag 寫明確的版本,最好再加上摘要(@sha256:…)。"),
    "ANS001": (Severity.HIGH, "Ansible 的指令直接插入變數", "CWE-78",
               "變數裡有空白、分號或反引號時,shell 會把它當成另一個指令。", "改用專用的模組;非用 shell 不可時加上 | quote。"),
    "ANS002": (Severity.MEDIUM, "Ansible 關掉憑證驗證", "CWE-295",
               "下載或呼叫 API 時不驗證憑證,中間人可以換掉內容。", "拿掉 validate_certs: no;內部憑證請加進信任清單。"),
    "ANS003": (Severity.MEDIUM, "Ansible 把檔案權限開成所有人可寫", "CWE-732",
               "任何帳號都能改這個檔案,包括換成惡意的程式或設定。", "改成 0644、0640、0755 這類只有擁有者能寫的權限。"),
    "ANS004": (Severity.MEDIUM, "Ansible 處理密碼的工作沒有 no_log", "CWE-532",
               "執行紀錄(包括 CI 的紀錄)會印出密碼。", "這個工作加上 no_log: true。"),
    "NGX001": (Severity.MEDIUM, "Nginx 會列出資料夾裡的檔案", "CWE-548",
               "訪客可以看到資料夾裡所有檔案的名稱,包括備份與設定檔。", "拿掉 autoindex on,或只在需要的 location 打開。"),
    "NGX002": (Severity.MEDIUM, "Nginx 允許舊的 TLS 版本", "CWE-327",
               "SSLv3、TLS 1.0、1.1 有已知的弱點,瀏覽器也已經不支援。", "只留 ssl_protocols TLSv1.2 TLSv1.3;"),
    "NGX003": (Severity.HIGH, "Nginx 的 alias 可以被用來讀上一層的檔案", "CWE-22",
               "location /static 沒有結尾的 /,搭配 alias /srv/static/;時,/static../ 會對到 /srv/,可以讀到網站以外的檔案。",
               "location 與 alias 兩邊都加上結尾的 /,或改用 root。"),
    "NGX004": (Severity.MEDIUM, "Nginx 允許所有網站跨來源存取", "CWE-942",
               "任何網站都能用使用者的瀏覽器讀這個服務的回應。", "只允許需要的來源。"),
    "CFN001": (Severity.HIGH, "CloudFormation 的 S3 儲存桶公開", "CWE-284",
               "所有人都能讀(或寫)這個儲存桶裡的檔案。", "拿掉 PublicRead,打開 PublicAccessBlockConfiguration。"),
    "CFN002": (Severity.HIGH, "CloudFormation 讓 SSH、RDP 或資料庫的連接埠對整個網際網路開放", "CWE-284",
               "全世界的掃描程式都會嘗試登入或攻擊這些服務。", "只允許公司的網段或跳板機;資料庫放在私有子網路。"),
    "CFN003": (Severity.MEDIUM, "CloudFormation 的資料庫可以從網際網路連線或沒有加密", "CWE-311",
               "資料庫暴露在網際網路上,或磁碟被拿走時資料是明文。", "PubliclyAccessible: false、StorageEncrypted: true。"),
    "CFN004": (Severity.HIGH, "CloudFormation 的權限政策允許所有動作", "CWE-269",
               "拿到這個角色的人可以對帳號裡的所有資源做任何事。", "只列需要的動作與資源。"),
    "CIW001": (Severity.HIGH, "CI 的指令直接插入 PR 的標題、說明或分支名稱", "CWE-78",
              "開 PR 的人可以把標題或分支名稱取成一段指令,CI 會在有密碼的環境裡執行它。", "先放進環境變數,指令裡用加了引號的 \"$VAR\";或只允許英數字的分支名稱。"),
    "CIW002": (Severity.MEDIUM, "CI 下載指令稿後直接執行", "CWE-494",
              "下載來源被竄改時,惡意指令稿會在有密碼的 CI 環境裡執行。", "先下載、驗證雜湊值,再執行;或用固定版本的映像檔。"),
    "CIW003": (Severity.LOW, "CI 用的映像檔沒有固定版本", "CWE-1104",
              "每次建置可能拿到不同的映像檔,結果無法重現,也可能突然帶進被竄改的版本。", "寫明確的版本標籤,最好再加上摘要(@sha256:…)。"),
    "CIW004": (Severity.MEDIUM, "CI 的資安檢查失敗也照樣通過", "CWE-1188",
              "SAST、相依套件或密碼掃描的工作設成 allow_failure / continueOnError,找到問題也不會擋下合併。", "拿掉 allow_failure;真的要先觀察時,寫明期限。"),
    "TFAZ001": (Severity.MEDIUM, "Azure 的資源開放公開存取", "CWE-284",
                "儲存體或資料庫可以從網際網路直接存取,設定錯一個權限就是資料外洩。", "改成 false,改用私人端點(private endpoint)。"),
    "TFAZ002": (Severity.MEDIUM, "Azure 允許舊的 TLS 版本", "CWE-327",
                "TLS 1.0、1.1 有已知的弱點。", "min_tls_version 設成 TLS1_2。"),
    "TFAZ003": (Severity.HIGH, "Azure 的網路規則讓 SSH 或 RDP 對整個網際網路開放", "CWE-284",
                "全世界的掃描程式都會嘗試登入。", "來源改成公司的網段,或改用 Azure Bastion。"),
    "TFAZ004": (Severity.MEDIUM, "Azure 的網站允許 HTTP", "CWE-319",
                "沒有加密的連線可以被看到與竄改。", "https_only = true。"),
    "TFGCP001": (Severity.HIGH, "GCP 的資源開放給所有人", "CWE-284",
                 "allUsers、allAuthenticatedUsers 等於任何人(或任何 Google 帳號)都能存取。", "改成指定的帳號或群組。"),
    "TFGCP002": (Severity.HIGH, "GCP 的防火牆讓 SSH 或 RDP 對整個網際網路開放", "CWE-284",
                 "全世界的掃描程式都會嘗試登入。", "source_ranges 改成公司的網段,或改用 IAP 轉送。"),
    "TFGCP003": (Severity.HIGH, "GCP 的 Cloud SQL 允許從整個網際網路連線", "CWE-284",
                 "資料庫暴露在網際網路上。", "authorized_networks 只放需要的網段,或改用私人 IP。"),
    "TFGCP004": (Severity.MEDIUM, "GCP 的資料庫連線沒有強制加密", "CWE-319",
                 "資料庫的連線內容可以被看到與竄改。", "require_ssl = true(或 ssl_mode = \"ENCRYPTED_ONLY\")。"),
    "APC001": (Severity.MEDIUM, "Apache 會列出資料夾裡的檔案", "CWE-548",
               "訪客可以看到資料夾裡所有檔案的名稱,包括備份與設定檔。", "改成 Options -Indexes。"),
    "APC002": (Severity.MEDIUM, "Apache 允許舊的 TLS 版本", "CWE-327",
               "SSLv3、TLS 1.0、1.1 有已知的弱點。", "SSLProtocol -all +TLSv1.2 +TLSv1.3"),
    "APC003": (Severity.HIGH, "Apache 讓整個磁碟都可以被存取", "CWE-284",
               "<Directory /> 設成 Require all granted,網站可以讀到伺服器上任何檔案。", "根目錄設成 Require all denied,只對網站的資料夾開放。"),
    "APC004": (Severity.MEDIUM, "Apache 允許所有網站跨來源存取", "CWE-942",
               "任何網站都能用使用者的瀏覽器讀這個服務的回應。", "只允許需要的來源。"),
    "DKR001": (Severity.MEDIUM, "Dockerfile 把檔案權限開成所有人可寫", "CWE-732",
               "容器裡任何帳號都能改這些檔案,包括換掉程式。", "改成 755 或 644,並用 COPY --chown 指定擁有者。"),
    "DKR002": (Severity.HIGH, "Dockerfile 建置時關掉憑證驗證", "CWE-295",
               "下載的套件或指令稿可以被中間人換掉,壞掉的東西會被做進映像檔。", "拿掉 -k、--insecure、--no-check-certificate、--trusted-host;內部憑證請加進信任清單。"),
    "DKR003": (Severity.HIGH, "Dockerfile 關掉 Node.js 或 Python 的憑證驗證", "CWE-295",
               "這個環境變數會讓容器裡所有的 HTTPS 連線都不驗證憑證。", "拿掉 NODE_TLS_REJECT_UNAUTHORIZED=0 / PYTHONHTTPSVERIFY=0。"),
    "CMP001": (Severity.HIGH, "Compose 給容器加了危險的權限", "CWE-250",
               "SYS_ADMIN、ALL 幾乎等於 root;容器被攻破時可以逃到主機上。", "拿掉 cap_add 裡的這些權限。"),
    "CMP002": (Severity.HIGH, "Compose 關掉容器的隔離保護", "CWE-693",
               "seccomp、AppArmor 設成 unconfined 時,容器可以呼叫所有的系統呼叫。", "拿掉 security_opt 裡的 unconfined。"),
    # 第 28 代:OpenAPI / Swagger 規格(YAML)
    "OAS001": (Severity.HIGH, "API 規格的伺服器用 http://", "CWE-319",
               "照規格產生的用戶端與文件都會走沒有加密的連線,權杖與資料可以被看到。", "servers 的網址改成 https://(本機的 localhost 不算)。"),
    "OAS002": (Severity.MEDIUM, "API 規格沒有定義任何驗證方式", "CWE-306",
               "沒有 securitySchemes(或 securityDefinitions),看不出這些端點要怎麼驗證,也可能真的都沒有驗證。",
               "在 components.securitySchemes 定義驗證方式,並用 security 套到全部或各個端點。"),
    "OAS003": (Severity.MEDIUM, "會修改資料的端點明確設成不用驗證", "CWE-306",
               "post / put / patch / delete 寫了 security: [],任何人都能呼叫。", "確認這個端點真的要公開;不是的話拿掉 security: []。"),
    "OAS004": (Severity.LOW, "API 金鑰放在網址的查詢參數裡", "CWE-598",
               "網址會被記在伺服器、代理與瀏覽器的紀錄裡,金鑰跟著外洩。", "改成放在標頭(in: header)。"),
    # 第 27 代:Azure Bicep(.bicep)
    "BCP001": (Severity.HIGH, "Bicep 的儲存體允許匿名讀取", "CWE-284",
               "allowBlobPublicAccess 打開時,容器設成公開就能被任何人下載。", "allowBlobPublicAccess: false。"),
    "BCP002": (Severity.HIGH, "Bicep 的服務允許 HTTP", "CWE-319",
               "沒有強制 HTTPS,傳輸的資料與金鑰可以被看到與竄改。", "supportsHttpsTrafficOnly: true / httpsOnly: true。"),
    "BCP003": (Severity.MEDIUM, "Bicep 允許舊的 TLS 版本", "CWE-327",
               "TLS 1.0、1.1 有已知的弱點。", "minimumTlsVersion: 'TLS1_2'(或 minTlsVersion: '1.2')。"),
    "BCP004": (Severity.HIGH, "Bicep 的防火牆對整個網際網路開放", "CWE-284",
               "0.0.0.0–255.255.255.255,或 SSH / RDP 對 * / Internet 開放,全世界的掃描程式都會嘗試登入。",
               "只放需要的網段;管理用的連線改用 Bastion 或 VPN。"),
    "BCP005": (Severity.HIGH, "Bicep 的參數把密碼寫成預設值", "CWE-798",
               "預設值會跟著範本進版本控制,部署時沒有另外給就用這個值。", "拿掉預設值,加上 @secure(),部署時從 Key Vault 讀。"),
    "K8S001": (Severity.HIGH, "Kubernetes 的容器加了危險的權限", "CWE-250",
               "SYS_ADMIN、NET_ADMIN、ALL 幾乎等於 root,容器被攻破時可以逃到節點上。", "拿掉這些 capabilities,需要的話只加最小的那一個。"),
    "K8S002": (Severity.LOW, "Kubernetes 的容器沒有禁止提升權限", "CWE-250",
               "沒有 allowPrivilegeEscalation: false 時,容器裡的程式可以透過 setuid 取得更高的權限。", "securityContext 加上 allowPrivilegeEscalation: false。"),
}


def _finding(path: str, rule: str, line: int, snippet: str) -> Finding:
    severity, title, cwe, risk, suggestion = RULES[rule]
    return Finding(rule_id=rule, source="config", category="security", severity=severity, title=title,
                   message=f"第 {line} 行:{title}。", risk=risk, suggestion=suggestion, cwe=cwe, file_path=path,
                   line_start=line, line_end=line, snippet=snippet.strip()[:200])


CI_FILES = {".gitlab-ci.yml": "ci", "azure-pipelines.yml": "ci", "azure-pipelines.yaml": "ci", "bitbucket-pipelines.yml": "ci",
            ".travis.yml": "ci", "cloudbuild.yaml": "ci", "cloudbuild.yml": "ci", "buildspec.yml": "ci"}


def kind_of(path: str, text: str) -> str:
    """helm、ansible、nginx、cloudformation、kubernetes、ci(GitHub Actions 以外的 CI 設定),或空字串。"""
    name = path.rsplit("/", 1)[-1].lower()
    lowered = f"/{path.lower()}"
    by_name = _kind_by_name(name, lowered)
    if by_name or not name.endswith((".yml", ".yaml", ".template", ".json")):          # .json:第 28 代 JSON 的 API 規格
        return by_name
    return _kind_by_content(name, lowered, text)


def _kind_by_name(name: str, lowered: str) -> str:
    if name == "dockerfile" or name.startswith("dockerfile.") or name.endswith(".dockerfile"):
        return "dockerfile"
    if name.startswith(("docker-compose", "compose.")) and name.endswith((".yml", ".yaml")):
        return "compose"
    if name.endswith(".tf"):
        return "terraform"
    if name.endswith(".bicep"):
        return "bicep"
    if name in (".htaccess", "httpd.conf", "apache2.conf") or name.endswith(".conf") and "/apache" in lowered:
        return "apache"
    if name in CI_FILES or "/.circleci/" in lowered and name.endswith((".yml", ".yaml")) or "/.gitlab/ci/" in lowered:
        return "ci"
    if name == "nginx.conf" or name.endswith(".conf") and any(part in lowered for part in ("/nginx/", "/sites-", "/conf.d/")):
        return "nginx"
    return ""


def _has(pattern: str, text: str) -> bool:
    return re.search(pattern, text, re.MULTILINE) is not None


def _is_helm(name: str, lowered: str, text: str) -> bool:
    return name.startswith("values") and ("/charts/" in lowered or _has(r"^image:\s*$", text))


def _is_cloudformation(name: str, lowered: str, text: str) -> bool:
    return _has(r"^AWSTemplateFormatVersion\s*:", text) or _has(r"^\s+Type:\s*['\"]?AWS::", text)


def _is_ansible(name: str, lowered: str, text: str) -> bool:
    playbook = _has(r"^\s*-?\s*hosts\s*:", text) and _has(r"^\s*-?\s*(?:tasks|roles|handlers)\s*:", text)
    return playbook or ("/roles/" in lowered and "/tasks/" in lowered)


def _is_kubernetes(name: str, lowered: str, text: str) -> bool:
    return _has(r"^\s*-?\s*apiVersion:", text) and _has(r"^\s*-?\s*kind:", text)


def _is_openapi(name: str, lowered: str, text: str) -> bool:
    # 第 28 代第 7 輪:JSON 的規格("openapi": "3.0.0")也認得
    return bool(re.search(r"""^\s*["']?(?:openapi["']?\s*:\s*['"]?3|swagger["']?\s*:\s*['"]?2)""", text[:4000], re.M))


_BY_CONTENT = (("openapi", _is_openapi), ("helm", _is_helm), ("cloudformation", _is_cloudformation), ("ansible", _is_ansible), ("kubernetes", _is_kubernetes))


def _kind_by_content(name: str, lowered: str, text: str) -> str:
    return next((kind for kind, test in _BY_CONTENT if test(name, lowered, text)), "")
    if name.startswith("values") and "/charts/" in lowered or (name.startswith("values") and re.search(r"^image:\s*$", text, re.MULTILINE)):
        return "helm"
    if re.search(r"^AWSTemplateFormatVersion\s*:", text, re.MULTILINE) or re.search(r"^\s+Type:\s*['\"]?AWS::", text, re.MULTILINE):
        return "cloudformation"
    if re.search(r"^\s*-?\s*hosts\s*:", text, re.MULTILINE) and re.search(r"^\s*-?\s*(?:tasks|roles|handlers)\s*:", text, re.MULTILINE) \
            or "/roles/" in lowered and "/tasks/" in lowered:
        return "ansible"
    if re.search(r"^\s*-?\s*apiVersion:", text, re.MULTILINE) and re.search(r"^\s*-?\s*kind:", text, re.MULTILINE):
        return "kubernetes"
    return ""


def findings(path: str, text: str) -> list[Finding]:
    kind = kind_of(path, text)
    check = {"helm": _helm, "ansible": _ansible, "nginx": _nginx, "cloudformation": _cloudformation, "kubernetes": _kubernetes,
             "ci": _ci, "terraform": _terraform, "apache": _apache, "dockerfile": _dockerfile, "compose": _compose,
             "bicep": _bicep, "openapi": _openapi}.get(kind)
    return check(path, text.splitlines()) if check else []


def _helm(path: str, lines: list[str]) -> list[Finding]:
    out = []
    for number, line in enumerate(lines, 1):
        if re.match(r"\s*(?:privileged|hostNetwork|hostPID):\s*true\b|\s*runAsUser:\s*0\s*$|\s*runAsNonRoot:\s*false\b", line):
            out.append(_finding(path, "HELM001", number, line))
        elif re.match(r"""\s*tag:\s*(?:["']?latest["']?|["']{2})?\s*(?:#.*)?$""", line):
            out.append(_finding(path, "HELM002", number, line))
    return out


_ANSIBLE_SHELL = re.compile(r"""^\s*-?\s*(?:ansible\.builtin\.)?(?:shell|command|raw)\s*:\s*(?!\|)(?P<rest>.*)$""")
_ANSIBLE_VAR = re.compile(r"""\{\{\s*(?!item\b)[^}|]+?\s*\}\}""")


def _ansible(path: str, lines: list[str]) -> list[Finding]:
    out = []
    for number, line in enumerate(lines, 1):
        shell = _ANSIBLE_SHELL.match(line)
        if shell and _ANSIBLE_VAR.search(shell.group("rest")) and "| quote" not in shell.group("rest"):
            out.append(_finding(path, "ANS001", number, line))
        elif re.match(r"""\s*validate_certs\s*:\s*(?:no|false|False|'no'|"no")\s*$""", line):
            out.append(_finding(path, "ANS002", number, line))
        elif re.match(r"""\s*mode\s*:\s*['"]?0?(?:777|666|776|767|677)['"]?\s*$""", line):
            out.append(_finding(path, "ANS003", number, line))
    out += _ansible_no_log(path, lines)
    return out


def _ansible_no_log(path: str, lines: list[str]) -> list[Finding]:
    """一個工作(以「- name:」開始)裡有 password: 這類的參數,但沒有 no_log。"""
    out, start = [], None
    for number, line in enumerate(lines + ["- name: end"], 1):
        if re.match(r"\s*- (?:name|hosts)\s*:", line):
            if start is not None:
                block = lines[start - 1:number - 1]
                secret = next((i for i, row in enumerate(block) if re.match(r"\s*\w*(?:password|passwd|secret|token)\w*\s*:\s*\S", row, re.IGNORECASE)), None)
                if secret is not None and not any(re.match(r"\s*no_log\s*:\s*(?:true|yes)", row, re.IGNORECASE) for row in block):
                    out.append(_finding(path, "ANS004", start + secret, block[secret]))
            start = number
    return out


def _nginx(path: str, lines: list[str]) -> list[Finding]:
    out = []
    location = ""
    for number, line in enumerate(lines, 1):
        code = line.split("#", 1)[0]
        opened = re.match(r"\s*location\s+(?:[=^~]+\s*)?(/\S*)\s*\{", code)
        if opened:
            location = opened.group(1)
        if re.search(r"\bautoindex\s+on\s*;", code):
            out.append(_finding(path, "NGX001", number, line))
        if re.search(r"\bssl_protocols\b[^;]*\b(?:SSLv2|SSLv3|TLSv1|TLSv1\.1)\b(?!\.)", code):
            out.append(_finding(path, "NGX002", number, line))
        alias = re.search(r"\balias\s+(\S+?/)\s*;", code)
        if alias and location and not location.endswith("/"):
            out.append(_finding(path, "NGX003", number, line))
        if re.search(r"""\badd_header\s+Access-Control-Allow-Origin\s+["']?\*""", code, re.IGNORECASE):
            out.append(_finding(path, "NGX004", number, line))
    return out


def _cloudformation(path: str, lines: list[str]) -> list[Finding]:
    out = []
    text = "\n".join(lines)
    for number, line in enumerate(lines, 1):
        if re.match(r"""\s*AccessControl\s*:\s*['"]?(?:PublicRead|PublicReadWrite)\b""", line):
            out.append(_finding(path, "CFN001", number, line))
        elif re.match(r"""\s*CidrIp\s*:\s*['"]?0\.0\.0\.0/0""", line) and _risky_port(lines, number):
            out.append(_finding(path, "CFN002", number, line))
        elif re.match(r"""\s*(?:PubliclyAccessible\s*:\s*['"]?true|StorageEncrypted\s*:\s*['"]?false)\b""", line, re.IGNORECASE):
            out.append(_finding(path, "CFN003", number, line))
        elif re.match(r"""\s*-?\s*Action\s*:\s*['"]?\*['"]?\s*$""", line) and "Resource" in text:
            out.append(_finding(path, "CFN004", number, line))
    return out


def _risky_port(lines: list[str], number: int) -> bool:
    """CidrIp 所在的那一條規則(同一個「- 」項目)的 FromPort / ToPort 範圍包含 SSH、RDP 或常見的資料庫連接埠。"""
    start = next((i for i in range(number - 1, max(-1, number - 12), -1) if re.match(r"\s*-\s", lines[i])), max(0, number - 6))
    indent = len(lines[start]) - len(lines[start].lstrip())
    end = next((i for i in range(start + 1, min(len(lines), start + 15))
                if lines[i].strip() and len(lines[i]) - len(lines[i].lstrip()) <= indent), min(len(lines), start + 15))
    near = "\n".join(lines[start:end])
    ports = [int(p) for p in re.findall(r"(?:FromPort|ToPort)\s*:\s*['\"]?(\d+)", near)]
    if not ports:
        return False
    low, high = min(ports), max(ports)
    return any(low <= port <= high for port in (22, 3389, 3306, 5432, 1433, 27017, 6379))


def _kubernetes(path: str, lines: list[str]) -> list[Finding]:
    out = []
    for number, line in enumerate(lines, 1):
        if re.match(r"""\s*-?\s*["']?(?:SYS_ADMIN|NET_ADMIN|ALL|SYS_PTRACE)["']?\s*$""", line) and _inside_add(lines, number) or re.match(r"\s*add\s*:\s*\[[^\]]*\b(?:SYS_ADMIN|NET_ADMIN|ALL|SYS_PTRACE)\b", line):
            out.append(_finding(path, "K8S001", number, line))
    text = "\n".join(lines)
    if re.search(r"^\s*securityContext\s*:\s*$", text, re.MULTILINE) and re.search(r"^\s*-?\s*image\s*:", text, re.MULTILINE) \
            and "allowPrivilegeEscalation" not in text:
        line = next(i for i, row in enumerate(lines, 1) if re.match(r"\s*securityContext\s*:\s*$", row))
        out.append(_finding(path, "K8S002", line, lines[line - 1]))
    return out


def _inside_add(lines: list[str], number: int) -> bool:
    for row in reversed(lines[max(0, number - 6):number - 1]):
        if re.match(r"\s*add\s*:\s*$", row):
            return True
        if re.match(r"\s*\w+\s*:", row) and not re.match(r"\s*-", row):
            return False
    return False


# 第 22 代第 2 輪:GitHub Actions 以外的 CI(GitLab、Azure Pipelines、CircleCI、Bitbucket、Travis、Cloud Build、CodeBuild)
# 執行之前就被 CI 換成文字的寫法才危險(換進去之後才交給 shell):Azure 的 $(…) 巨集、CircleCI 的 << … >>。
# GitLab、Bitbucket、Travis 的 $CI_COMMIT_BRANCH 是環境變數,shell 展開時不會再執行裡面的內容,只有 eval 或 sh -c 才危險
_CI_TEMPLATE = re.compile(r"""\$\((?:Build\.SourceBranch(?:Name)?|Build\.SourceVersionMessage|System\.PullRequest\.(?:SourceBranch|Title)|"""
                          r"""Build\.RequestedFor)\)|<<\s*pipeline\.git\.(?:branch|tag)\s*>>""")
_CI_EVAL = re.compile(r"""\b(?:eval|(?:ba)?sh\s+-c)\s+["']?[^"'\n]*\$\{?(?:CI_COMMIT_(?:MESSAGE|TITLE|DESCRIPTION|BRANCH|REF_NAME)|"""
                      r"""CI_MERGE_REQUEST_(?:TITLE|DESCRIPTION|SOURCE_BRANCH_NAME)|BITBUCKET_BRANCH|CIRCLE_BRANCH|TRAVIS_(?:BRANCH|COMMIT_MESSAGE))\b""")
_CI_SCRIPT_LINE = re.compile(r"""^\s*(?:-\s+)?(?:script|bash|run|command|inline(?:Script)?|powershell|pwsh)\s*:|^\s*-\s+(?![\w.-]+\s*:)""")


def _ci(path: str, lines: list[str]) -> list[Finding]:
    out = []
    security_job = False
    for number, line in enumerate(lines, 1):
        code = line.split(" #", 1)[0]
        if re.match(r"^[\w.-]*(?:sast|secret|dependency|security|audit|scan)[\w.-]*\s*:\s*$", code, re.IGNORECASE):
            security_job = True
        elif re.match(r"^[\w.-]+\s*:\s*$", code):
            security_job = False
        if _CI_SCRIPT_LINE.match(code) and (_CI_TEMPLATE.search(code) or _CI_EVAL.search(code)):
            out.append(_finding(path, "CIW001", number, line))
        elif re.search(r"""\b(?:curl|wget)\b[^|#]*\|\s*(?:sudo\s+)?(?:ba)?sh\b""", code):
            out.append(_finding(path, "CIW002", number, line))
        elif _unpinned_image(code):
            out.append(_finding(path, "CIW003", number, line))
        elif security_job and re.match(r"""\s*(?:allow_failure|continueOnError|continue-on-error)\s*:\s*true\b""", code):
            out.append(_finding(path, "CIW004", number, line))
    return out


def _unpinned_image(code: str) -> bool:
    """image: node、image: node:latest 算沒有固定版本;node:20、node@sha256:… 算有。變數($IMAGE)看不出來,不算。"""
    match = re.match(r"""\s*(?:-\s+)?image\s*:\s*(?:name\s*:\s*)?['"]?([\w./:@-]+)['"]?\s*$""", code)
    if not match or "@sha256" in match.group(1):
        return False
    last = match.group(1).rsplit("/", 1)[-1]
    return ":" not in last or last.endswith(":latest")


# 第 22 代第 3 輪:Terraform 的 Azure(AWS 的在 config_checks.py;GCP 在第 4 輪)
_TF_LINES = [
    ("TFAZ001", re.compile(r"""^\s*(?:allow_blob_public_access|allow_nested_items_to_be_public|public_network_access_enabled)\s*=\s*true\b""")),
    ("TFAZ002", re.compile(r"""^\s*(?:min_tls_version|minimum_tls_version|ssl_minimal_tls_version_enforced)\s*=\s*"(?:TLS1_0|TLS1_1|1\.0|1\.1|TLS1_0)["]""")),
    ("TFGCP001", re.compile(r"""^\s*(?:member|members)\s*=\s*\[?\s*["'](?:allUsers|allAuthenticatedUsers)["']""")),
    ("TFGCP004", re.compile(r"""^\s*require_ssl\s*=\s*false\b""")),
    ("TFAZ004", re.compile(r"""^\s*https_only\s*=\s*false\b""")),
]


def _blocks(lines: list[str]):
    """Terraform 的每一個 resource / 巢狀區塊:(開始的行號, 區塊裡的每一行)。只看大括號,不解析 HCL。"""
    stack: list[int] = []
    for number, line in enumerate(lines, 1):
        code = line.split("#", 1)[0]
        for _ in range(code.count("{")):
            stack.append(number)
        for _ in range(code.count("}")):
            if stack:
                start = stack.pop()
                yield start, lines[start - 1:number]


def _terraform(path: str, lines: list[str]) -> list[Finding]:
    out = []
    for number, line in enumerate(lines, 1):
        for rule, pattern in _TF_LINES:
            if pattern.match(line):
                out.append(_finding(path, rule, number, line))
    reported: set[tuple[str, int]] = set()
    for start, block in _blocks(lines):                    # 內層的區塊先出來:外層包著同一段的不再報
        rule = _open_admin_port("\n".join(block))
        if not rule:
            continue
        evidence = next((start + i for i, row in enumerate(block) if re.search(r"0\.0\.0\.0/0|\"\*\"|\"Internet\"", row)), start)
        if (rule, evidence) not in reported:
            reported.add((rule, evidence))
            out.append(_finding(path, rule, start, block[0]))
    return out


def _open_admin_port(text: str) -> str:
    """一個網路規則區塊:來源是整個網際網路、而且連接埠包含 22 或 3389。回傳規則代號或空字串。"""
    if re.search(r"""source_ranges\s*=\s*\[[^\]]*"0\.0\.0\.0/0["]""", text) and re.search(r"""^\s*allow\s*\{""", text, re.MULTILINE):
        ports = re.findall(r"""ports\s*=\s*\[([^\]]*)\]""", text)
        listed = [p.strip().strip('"') for group in ports for p in group.split(",") if p.strip()]
        if not ports or any(_covers_admin_port(p) for p in listed):
            return "TFGCP002"
    if re.search(r"""authorized_networks\s*\{[^}]*value\s*=\s*"0\.0\.0\.0/0["]""", text):
        return "TFGCP003"
    if re.search(r"""source_address_prefix\s*=\s*"(?:\*|Internet|0\.0\.0\.0/0)["]""", text) and re.search(r"""access\s*=\s*"Allow["]""", text):
        ports = re.findall(r"""destination_port_ranges?\s*=\s*\[?\s*"([\d*-]+)["]""", text)
        if any(_covers_admin_port(p) for p in ports):
            return "TFAZ003"
    return ""


def _covers_admin_port(text: str) -> bool:
    if text == "*":
        return True
    low, _, high = text.partition("-")
    return any(int(low) <= port <= int(high or low) for port in (22, 3389)) if low.isdigit() and (high or low).isdigit() else False


# 第 22 代第 5 輪:Apache(httpd.conf、apache2.conf、.htaccess、apache/ 底下的 .conf)
def _apache(path: str, lines: list[str]) -> list[Finding]:
    out = []
    root_block = False
    for number, line in enumerate(lines, 1):
        code = line.split("#", 1)[0]
        if re.match(r"\s*<Directory\s+\"?/\"?\s*>", code, re.IGNORECASE):
            root_block = True
        elif re.match(r"\s*</Directory>", code, re.IGNORECASE):
            root_block = False
        if re.match(r"\s*Options\b(?![^\n]*-Indexes)[^\n]*\bIndexes\b", code, re.IGNORECASE):
            out.append(_finding(path, "APC001", number, line))
        if re.match(r"\s*SSLProtocol\b", code, re.IGNORECASE) and re.search(r"(?<![-\w])\+?(?:SSLv3|TLSv1|TLSv1\.1)\b(?!\.[23])", code) \
                and not re.search(r"-all\b(?![^\n]*\+(?:SSLv3|TLSv1(?:\.1)?)\b(?!\.[23]))", code, re.IGNORECASE):
            out.append(_finding(path, "APC002", number, line))
        if root_block and re.match(r"\s*Require\s+all\s+granted", code, re.IGNORECASE):
            out.append(_finding(path, "APC003", number, line))
        if re.search(r"Header\s+(?:always\s+)?set\s+Access-Control-Allow-Origin\s+[\"']?\*", code, re.IGNORECASE):
            out.append(_finding(path, "APC004", number, line))
    return out


# 第 22 代第 6 輪:Dockerfile 與 Compose 再多幾條(原本的在 config_checks.py)
def _dockerfile(path: str, lines: list[str]) -> list[Finding]:
    out = []
    for number, line in enumerate(lines, 1):
        code = line.split(" #", 1)[0]
        if re.match(r"\s*#", line):
            continue
        if re.search(r"\bchmod\s+(?:-R\s+)?(?:0?777|a\+rwx|o\+w)\b", code):
            out.append(_finding(path, "DKR001", number, line))
        if re.search(r"\bcurl\b[^&;|]*\s(?:-k|--insecure)\b|--no-check-certificate|\bpip3?\b[^&;|]*--trusted-host|"
                     r"\bnpm\s+config\s+set\s+strict-ssl\s+false|\bgit\s+config\b[^&;|]*http\.sslVerify\s+false", code):
            out.append(_finding(path, "DKR002", number, line))
        if re.search(r"""\bNODE_TLS_REJECT_UNAUTHORIZED\s*[= ]\s*["']?0|\bPYTHONHTTPSVERIFY\s*[= ]\s*["']?0""", code):
            out.append(_finding(path, "DKR003", number, line))
    return out


def _compose(path: str, lines: list[str]) -> list[Finding]:
    out = []
    in_caps = False
    for number, line in enumerate(lines, 1):
        code = line.split(" #", 1)[0]
        if re.match(r"\s*cap_add\s*:\s*$", code):
            in_caps = True
            continue
        if in_caps and not re.match(r"\s*-", code):
            in_caps = False
        if (in_caps and re.match(r"""\s*-\s*["']?(?:SYS_ADMIN|ALL|NET_ADMIN|SYS_PTRACE)["']?\s*$""", code)) \
                or re.match(r"\s*cap_add\s*:\s*\[[^\]]*\b(?:SYS_ADMIN|ALL|NET_ADMIN|SYS_PTRACE)\b", code):
            out.append(_finding(path, "CMP001", number, line))
        if re.search(r"(?:seccomp|apparmor)\s*[:=]\s*unconfined", code):
            out.append(_finding(path, "CMP002", number, line))
    return out


# ---- 第 27 代:Azure Bicep ----
_BICEP_LINES = [
    ("BCP001", re.compile(r"""^\s*allowBlobPublicAccess\s*:\s*true\b""")),
    ("BCP002", re.compile(r"""^\s*(?:supportsHttpsTrafficOnly|httpsOnly)\s*:\s*false\b""")),
    ("BCP003", re.compile(r"""^\s*(?:minimumTlsVersion\s*:\s*'TLS1_[01]'|minTlsVersion\s*:\s*'1\.[01]')""")),
    ("BCP005", re.compile(r"""^\s*param\s+\w*(?:[Pp]assword|[Ss]ecret|[Kk]ey|[Tt]oken)\w*\s+string\s*=\s*'[^'$]{4,}'""")),
]
_BICEP_OPEN = re.compile(r"""^\s*sourceAddressPrefix\s*:\s*'(?:\*|Internet|0\.0\.0\.0/0)'""")
_BICEP_ADMIN = re.compile(r"""^\s*destinationPortRange\s*:\s*'(?:22|3389|\*)'""")


def _bicep(path: str, lines: list[str]) -> list[Finding]:
    out = []
    for number, line in enumerate(lines, 1):
        rule = next((r for r, pattern in _BICEP_LINES if pattern.match(line)), "")
        if rule:
            out.append(_finding(path, rule, number, line))
        elif re.match(r"""^\s*startIpAddress\s*:\s*'0\.0\.0\.0'""", line) and \
                any("'255.255.255.255'" in row for row in lines[number:number + 3]):
            out.append(_finding(path, "BCP004", number, line))
        elif _BICEP_OPEN.match(line) and _nsg_allows_admin(lines, number):
            out.append(_finding(path, "BCP004", number, line))
    return out


def _nsg_allows_admin(lines: list[str], number: int) -> bool:
    """同一條安全規則(前後 8 行內)開放 SSH / RDP,而且是 Allow、Inbound。"""
    block = lines[max(0, number - 8):number + 8]
    return any(_BICEP_ADMIN.match(row) for row in block) and any(re.search(r"access\s*:\s*'Allow'", row) for row in block) \
        and not any(re.search(r"direction\s*:\s*'Outbound'", row) for row in block)


# ---- 第 28 代:OpenAPI / Swagger 規格 ----
# 鍵可以有引號(JSON 的規格):"url": "http://…"
_OAS_HTTP = re.compile(r"""^\s*-?\s*\{?\s*["']?url["']?\s*:\s*['"]?http://(?!localhost\b|127\.0\.0\.1\b|0\.0\.0\.0\b|\{)""")
_OAS_SCHEMES = re.compile(r"""^\s*["']?schemes["']?\s*:\s*\[\s*['"]?http['"]?\s*\]|^\s*-\s*http\s*$""")
_OAS_WRITE = re.compile(r"""^(\s+)["']?(post|put|patch|delete)["']?\s*:\s*\{?\s*$""")


def _openapi(path: str, lines: list[str]) -> list[Finding]:
    out = []
    text = "\n".join(lines)
    in_scheme_key = False
    for number, line in enumerate(lines, 1):
        if _OAS_HTTP.match(line) or _OAS_SCHEMES.match(line):
            out.append(_finding(path, "OAS001", number, line))
        if re.match(r"""\s*["']?type["']?\s*:\s*['"]?apiKey""", line):
            in_scheme_key = True
        elif in_scheme_key and re.match(r"""\s*["']?in["']?\s*:\s*['"]?query""", line):
            out.append(_finding(path, "OAS004", number, line))
            in_scheme_key = False
        write = _OAS_WRITE.match(line)
        if write:
            spot = _unauthenticated(lines, number, len(write.group(1)))
            if spot:
                out.append(_finding(path, "OAS003", spot, lines[spot - 1]))
    if re.search(r"""^\s{0,2}["']?paths["']?\s*:""", text, re.M) and \
            not re.search(r"""^\s*["']?(?:securitySchemes|securityDefinitions)["']?\s*:""", text, re.M):
        line = next((i for i, row in enumerate(lines, 1) if re.match(r"""\s{0,2}["']?paths""", row)), 1)
        out.append(_finding(path, "OAS002", line, lines[line - 1]))
    return out


def _unauthenticated(lines: list[str], number: int, indent: int) -> int:
    """這個操作(post / put…)的區塊裡寫了 security: [] 的那一行;沒有回傳 0。"""
    for offset, row in enumerate(lines[number:number + 200], number + 1):
        stripped = row.strip()
        if stripped and len(row) - len(row.lstrip()) <= indent:
            return 0
        if re.match(r"""\s*["']?security["']?\s*:\s*\[\s*\]""", row):
            return offset
    return 0
