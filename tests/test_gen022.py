"""第 22 代:部署設定的範圍。"""
from __future__ import annotations

from pathlib import Path


def _found(path: str, text: str) -> list[tuple[str, int]]:
    from codereview.analyzers.infra_checks import findings

    return sorted((f.rule_id, f.line_start) for f in findings(path, text))


# ---- 第 1 輪:Helm、Ansible、Nginx、CloudFormation、Kubernetes ----
def test_helm_values():
    text = "image:\n  repository: shop/api\n  tag: latest\nsecurityContext:\n  privileged: true\n  runAsUser: 0\n"
    assert _found("charts/api/values.yaml", text) == [("HELM001", 5), ("HELM001", 6), ("HELM002", 3)]
    assert _found("charts/api/values.yaml", "image:\n  tag: 1.4.2\nsecurityContext:\n  runAsNonRoot: true\n") == []


def test_ansible_playbook():
    text = """- hosts: web
  tasks:
    - name: clean
      shell: rm -rf {{ target_dir }}/cache
    - name: safe clean
      shell: rm -rf {{ target_dir | quote }}/cache
    - name: download
      get_url:
        url: https://example.com/a.tgz
        dest: /tmp/a.tgz
        validate_certs: no
        mode: '0777'
    - name: create user
      user:
        name: app
        password: "{{ app_password }}"
    - name: create admin
      user:
        name: admin
        password: "{{ admin_password }}"
      no_log: true
"""
    assert _found("deploy/site.yml", text) == [("ANS001", 4), ("ANS002", 11), ("ANS003", 12), ("ANS004", 16)]


def test_nginx_config():
    text = """server {
    listen 443 ssl;
    ssl_protocols TLSv1 TLSv1.2;
    location /static {
        alias /srv/app/static/;
    }
    location /files/ {
        alias /srv/files/;
        autoindex on;
    }
    add_header Access-Control-Allow-Origin *;
    # autoindex on;
}
"""
    assert _found("deploy/nginx/site.conf", text) == [("NGX001", 9), ("NGX002", 3), ("NGX003", 5), ("NGX004", 11)]
    assert _found("nginx.conf", "ssl_protocols TLSv1.2 TLSv1.3;\n") == []


def test_cloudformation_template():
    text = """AWSTemplateFormatVersion: '2010-09-09'
Resources:
  Bucket:
    Type: AWS::S3::Bucket
    Properties:
      AccessControl: PublicRead
  Sg:
    Type: AWS::EC2::SecurityGroup
    Properties:
      SecurityGroupIngress:
        - IpProtocol: tcp
          FromPort: 22
          ToPort: 22
          CidrIp: 0.0.0.0/0
        - IpProtocol: tcp
          FromPort: 443
          ToPort: 443
          CidrIp: 0.0.0.0/0
  Db:
    Type: AWS::RDS::DBInstance
    Properties:
      PubliclyAccessible: true
      StorageEncrypted: false
  Policy:
    Type: AWS::IAM::Policy
    Properties:
      PolicyDocument:
        Statement:
          - Effect: Allow
            Action: "*"
            Resource: "*"
"""
    assert _found("infra/stack.yaml", text) == [("CFN001", 6), ("CFN002", 14), ("CFN003", 22), ("CFN003", 23), ("CFN004", 30)]


def test_kubernetes_capabilities():
    text = """apiVersion: v1
kind: Pod
spec:
  containers:
    - name: app
      image: shop/api:1.0
      securityContext:
        capabilities:
          add:
            - SYS_ADMIN
"""
    assert _found("k8s/pod.yaml", text) == [("K8S001", 10), ("K8S002", 7)]
    safe = text.replace("          add:\n            - SYS_ADMIN\n", "          drop: [\"ALL\"]\n        allowPrivilegeEscalation: false\n")
    assert _found("k8s/pod.yaml", safe) == []


def test_scan_checks_infra_files(store, tmp_path):
    from codereview.discovery import language_of
    from codereview.scan import ScanOptions, run_scan

    assert language_of(Path("deploy/nginx/site.conf")) == "nginx" and language_of(Path("nginx.conf")) == "nginx"
    root = tmp_path / "ops"
    (root / "nginx").mkdir(parents=True)
    (root / "nginx" / "site.conf").write_text("server {\n  autoindex on;\n}\n", encoding="utf-8")
    (root / "site.yml").write_text("- hosts: all\n  tasks:\n    - shell: echo {{ msg }}\n", encoding="utf-8")
    result = run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    rules = {(f.rule_id, f.file_path) for f in result.findings}
    assert ("NGX001", "nginx/site.conf") in rules and ("ANS001", "site.yml") in rules



# ---- 第 2 輪:GitHub Actions 以外的 CI ----
def test_gitlab_ci():
    text = """image: node
build:
  image: python:3.12
  script:
    - echo "Building $CI_COMMIT_BRANCH"
    - ./deploy.sh $CI_MERGE_REQUEST_TITLE
    - eval "deploy $CI_COMMIT_MESSAGE"
    - curl -sSL https://get.example.com | bash
    - echo "$CI_COMMIT_BRANCH"
sast:
  allow_failure: true
test:
  allow_failure: true
"""
    assert _found(".gitlab-ci.yml", text) == [("CIW001", 7), ("CIW002", 8), ("CIW003", 1), ("CIW004", 11)]   # 環境變數直接用不算


def test_azure_and_circleci():
    azure = "steps:\n- script: git checkout $(System.PullRequest.SourceBranch)\n- task: Npm@1\n"
    assert _found("azure-pipelines.yml", azure) == [("CIW001", 2)]
    circle = "jobs:\n  build:\n    docker:\n      - image: cimg/node:20.1\n    steps:\n      - run: echo << pipeline.git.branch >>\n"
    assert _found(".circleci/config.yml", circle) == [("CIW001", 6)]



# ---- 第 3 輪:Terraform 的 Azure ----
def test_terraform_azure():
    text = """resource "azurerm_storage_account" "data" {
  name                     = "data"
  allow_blob_public_access = true
  min_tls_version          = "TLS1_0"
}

resource "azurerm_network_security_rule" "ssh" {
  name                       = "ssh"
  access                     = "Allow"
  source_address_prefix      = "*"
  destination_port_range     = "22"
}

resource "azurerm_network_security_rule" "web" {
  access                     = "Allow"
  source_address_prefix      = "Internet"
  destination_port_range     = "443"
}

resource "azurerm_app_service" "site" {
  https_only = false
}
"""
    assert _found("infra/main.tf", text) == [("TFAZ001", 3), ("TFAZ002", 4), ("TFAZ003", 7), ("TFAZ004", 21)]



# ---- 第 4 輪:Terraform 的 GCP ----
def test_terraform_gcp():
    text = """resource "google_storage_bucket_iam_member" "public" {
  bucket = google_storage_bucket.data.name
  role   = "roles/storage.objectViewer"
  member = "allUsers"
}

resource "google_compute_firewall" "ssh" {
  name    = "ssh"
  allow {
    protocol = "tcp"
    ports    = ["22", "80"]
  }
  source_ranges = ["0.0.0.0/0"]
}

resource "google_compute_firewall" "web" {
  allow {
    protocol = "tcp"
    ports    = ["443"]
  }
  source_ranges = ["0.0.0.0/0"]
}

resource "google_sql_database_instance" "db" {
  settings {
    ip_configuration {
      require_ssl = false
      authorized_networks {
        value = "0.0.0.0/0"
      }
    }
  }
}
"""
    found = _found("infra/gcp.tf", text)
    assert ("TFGCP001", 4) in found and ("TFGCP002", 7) in found and ("TFGCP004", 27) in found
    assert any(rule == "TFGCP003" for rule, _line in found)
    assert not any(rule == "TFGCP002" and line == 17 for rule, line in found)               # 443 不報



# ---- 第 5 輪:Apache ----
def test_apache_config():
    text = """<Directory />
    Require all granted
</Directory>
<Directory /var/www/html>
    Options Indexes FollowSymLinks
    Require all granted
</Directory>
SSLProtocol all -SSLv3 +TLSv1.1
Header set Access-Control-Allow-Origin "*"
"""
    assert _found("conf/httpd.conf", text) == [("APC001", 5), ("APC002", 8), ("APC003", 2), ("APC004", 9)]
    safe = "Options -Indexes +FollowSymLinks\nSSLProtocol -all +TLSv1.2 +TLSv1.3\n"
    assert _found(".htaccess", safe) == []



# ---- 第 6 輪:Dockerfile 與 Compose ----
def test_dockerfile_more():
    text = """FROM node:20
RUN chmod -R 777 /app
RUN curl -k https://example.com/setup.sh -o setup.sh
ENV NODE_TLS_REJECT_UNAUTHORIZED=0
# RUN chmod 777 /tmp
RUN pip install --trusted-host pypi.example.com -r requirements.txt
"""
    assert _found("Dockerfile", text) == [("DKR001", 2), ("DKR002", 3), ("DKR002", 6), ("DKR003", 4)]


def test_compose_more():
    text = """services:
  app:
    image: shop/api:1.0
    cap_add:
      - SYS_ADMIN
      - NET_BIND_SERVICE
    security_opt:
      - seccomp:unconfined
  worker:
    cap_add: ["ALL"]
"""
    assert _found("docker-compose.yml", text) == [("CMP001", 5), ("CMP001", 10), ("CMP002", 8)]



# ---- 第 9 輪:補強 ----
def test_infra_checks_stay_fast_on_big_and_broken_files():
    import time

    from codereview.analyzers.infra_checks import findings

    big_yaml = "AWSTemplateFormatVersion: '2010'\nResources:\n" + "  - CidrIp: 0.0.0.0/0\n    FromPort: 443\n" * 20000
    broken_tf = "resource \"a\" \"b\" {\n" * 3000 + "}\n" * 10
    hostile = ["- script: " + "$(Build.SourceBranch)" * 200, "location /" + "a" * 5000 + " {", "  image: " + "a/" * 2000]
    start = time.perf_counter()
    findings("stack.yaml", big_yaml)
    findings("main.tf", broken_tf)
    for line in hostile:
        findings("azure-pipelines.yml", line + "\n")
        findings("nginx.conf", line + "\n")
    assert time.perf_counter() - start < 5


def test_every_infra_rule_is_in_the_catalog():
    from codereview.analyzers.infra_checks import RULES
    from codereview.checks.catalog import CATALOG

    prefixes = [p for check in CATALOG for p in check.rules]
    assert all(any(rule.startswith(p) for p in prefixes) for rule in RULES)
