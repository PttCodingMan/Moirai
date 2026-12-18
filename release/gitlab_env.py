"""gitlab_env.py up|down: a GitLab CE on Kubernetes for remote.py gitlab to run against.

up starts GitLab in its own namespace, waits until it answers, makes a token for root, keeps it in a folder of its own
and creates the project remote.py pushes to. down deletes the namespace and waits until it is gone.
Needs kubectl, with $KUBECONFIG pointing at a cluster whose NodePorts answer on localhost, such as k3s.
"""
import json
import os
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

NAMESPACE = os.environ.get("PLYLINE_GITLAB_NAMESPACE") or "plyline-release"
# GitLab listens on the port of its external URL, so the NodePort, the service and the container share one port
PORT = int(os.environ.get("PLYLINE_GITLAB_PORT") or "30929")
HOST = f"http://localhost:{PORT}"
IMAGE = "gitlab/gitlab-ce:18.5.0-ce.0"
CONFIG = Path(os.environ.get("PLYLINE_GITLAB_DIR") or Path.home() / ".cache" / "plyline-release")
TOKEN_FILE = CONFIG / "token"
PROJECT = "root/plyline-e2e"
READY_WAIT_S = 900

MANIFEST = f"""
apiVersion: apps/v1
kind: Deployment
metadata: {{name: gitlab}}
spec:
  selector: {{matchLabels: {{app: gitlab}}}}
  template:
    metadata: {{labels: {{app: gitlab}}}}
    spec:
      hostname: gitlab
      containers:
        - name: gitlab
          image: {IMAGE}
          env:
            - name: GITLAB_OMNIBUS_CONFIG
              value: |
                external_url '{HOST}'
                puma['worker_processes'] = 0
                sidekiq['concurrency'] = 5
                prometheus_monitoring['enable'] = false
          ports: [{{containerPort: {PORT}}}]
          resources:
            requests: {{cpu: "1", memory: 3Gi}}
            limits: {{cpu: "4", memory: 8Gi}}
          volumeMounts: [{{name: shm, mountPath: /dev/shm}}]
      volumes:
        - name: shm
          emptyDir: {{medium: Memory, sizeLimit: 256Mi}}
---
apiVersion: v1
kind: Service
metadata: {{name: gitlab}}
spec:
  type: NodePort
  selector: {{app: gitlab}}
  ports: [{{port: {PORT}, targetPort: {PORT}, nodePort: {PORT}}}]
"""


def kubectl(*args, stdin=None):
    return subprocess.run(["kubectl", "-n", NAMESPACE, *args], input=stdin, check=True, text=True,
                          stdout=subprocess.PIPE).stdout


def answers():
    try:
        with urllib.request.urlopen(f"{HOST}/users/sign_in", timeout=10) as response:
            return response.status == 200
    except (urllib.error.URLError, OSError):
        return False


def wait_until_up():
    end = time.time() + READY_WAIT_S
    while not answers():
        if time.time() > end:
            sys.exit(f"GitLab doesn't answer at {HOST} after {READY_WAIT_S}s; see kubectl -n {NAMESPACE} logs deploy/gitlab")
        time.sleep(10)


def make_root_token():
    """A new token for root that can use the API and push"""
    token = "glpat-" + secrets.token_hex(16)
    ruby = ("t = User.find_by_username('root').personal_access_tokens.create!(name: 'plyline-release', "
            "scopes: [:api, :write_repository], expires_at: 7.days.from_now); "
            f"t.set_token('{token}'); t.save!")
    kubectl("exec", "deploy/gitlab", "--", "gitlab-rails", "runner", ruby)
    return token


def token():
    if not TOKEN_FILE.exists():
        sys.exit(f"No GitLab token in {TOKEN_FILE}; run release/gitlab_env.py up first")
    return TOKEN_FILE.read_text().strip()


def api(method, path, data=None):
    """Calls GitLab's REST API as root; returns the parsed answer, or None when it is empty"""
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    request = urllib.request.Request(f"{HOST}/api/v4/{path}", data=body, method=method,
                                     headers={"PRIVATE-TOKEN": token()})
    with urllib.request.urlopen(request, timeout=60) as response:
        text = response.read().decode()
    return json.loads(text) if text else None


def project_path():
    return f"projects/{urllib.parse.quote(PROJECT, safe='')}"


def create_project():
    # A README gives the project main as its default branch, which GitLab protects and won't delete, so the branches
    # remote.py creates and deletes are never the default one
    api("POST", "projects", {"name": PROJECT.split("/")[1], "visibility": "private", "initialize_with_readme": "true"})


def up():
    subprocess.run(["kubectl", "create", "namespace", NAMESPACE], check=True)
    kubectl("apply", "-f", "-", stdin=MANIFEST)
    print(f"Waiting for GitLab at {HOST}; it takes about five minutes", flush=True)
    wait_until_up()
    CONFIG.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(make_root_token())
    TOKEN_FILE.chmod(0o600)
    create_project()
    print(f"GitLab is up with {HOST}/{PROJECT}. Run: python3 release/remote.py gitlab")


def down():
    subprocess.run(["kubectl", "delete", "namespace", NAMESPACE, "--wait=true"], check=True)
    TOKEN_FILE.unlink(missing_ok=True)


def main(args):
    if args == ["up"]:
        up()
    elif args == ["down"]:
        down()
    else:
        sys.exit(__doc__.splitlines()[0])


if __name__ == "__main__":
    main(sys.argv[1:])
