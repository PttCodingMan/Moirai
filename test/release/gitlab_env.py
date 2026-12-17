"""gitlab_env.py up|down: a GitLab CE with a shell runner on Kubernetes, for the release check to run the scripts on.

up starts GitLab in its own namespace, waits until it answers, makes a token for root, logs glab in with it in a
config folder of its own and registers the runner. It prints the variables check.py needs. down deletes the namespace.
Needs kubectl, with $KUBECONFIG pointing at a cluster whose NodePorts answer on localhost, such as k3s.
"""
import json
import os
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

NAMESPACE = os.environ.get("PLYLINE_GITLAB_NAMESPACE") or "plyline-release"
# GitLab listens on the port of its external URL, so the NodePort, the service and the container share one port
PORT = int(os.environ.get("PLYLINE_GITLAB_PORT") or "30929")
HOST = f"http://localhost:{PORT}"
# The version the GitLab support was built and tested against
IMAGE = "gitlab/gitlab-ce:18.5.0-ce.0"
CONFIG = Path(os.environ.get("PLYLINE_GITLAB_DIR") or Path.home() / ".cache" / "plyline-release")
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
---
apiVersion: apps/v1
kind: Deployment
metadata: {{name: runner}}
spec:
  selector: {{matchLabels: {{app: runner}}}}
  template:
    metadata: {{labels: {{app: runner}}}}
    spec:
      containers:
        - name: runner
          image: gitlab/gitlab-runner:latest
          # The test project's pipeline runs Python tests, and the runner image has no Python.
          # The rest is the image's own entrypoint; the shell executor needs its working directory to exist.
          command: ["sh", "-c", "apt-get update -qq && apt-get install -y -qq python3 >/dev/null
            && mkdir -p /home/gitlab-runner && chown gitlab-runner /home/gitlab-runner
            && exec /usr/bin/dumb-init /entrypoint run --user=gitlab-runner --working-directory=/home/gitlab-runner"]
          resources:
            requests: {{cpu: 100m, memory: 128Mi}}
            limits: {{cpu: "2", memory: 1Gi}}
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


def root_token():
    """A new token for root that can use the API, push and create runners"""
    token = "glpat-" + secrets.token_hex(16)
    ruby = ("t = User.find_by_username('root').personal_access_tokens.create!(name: 'plyline-release', "
            "scopes: [:api, :create_runner, :write_repository], expires_at: 7.days.from_now); "
            f"t.set_token('{token}'); t.save!")
    kubectl("exec", "deploy/gitlab", "--", "gitlab-rails", "runner", ruby)
    return token


def glab_env():
    return {**os.environ, "GLAB_CONFIG_DIR": str(CONFIG / "glab"), "GITLAB_HOST": HOST, "GLAB_CHECK_UPDATE": "false"}


def glab_login(token):
    (CONFIG / "glab").mkdir(parents=True, exist_ok=True)
    host = HOST.split("://")[1]
    subprocess.run(["glab", "auth", "login", "--hostname", host, "--stdin", "--api-protocol", "http",
                    "--git-protocol", "http"], input=token, text=True, check=True, env=glab_env())


def register_runner():
    out = subprocess.run(["glab", "api", "-X", "POST", "user/runners", "-f", "runner_type=instance_type",
                          "-F", "run_untagged=true"], check=True, text=True, stdout=subprocess.PIPE,
                         env=glab_env()).stdout
    # Jobs reach GitLab by its service name; localhost would be the runner itself
    url = f"http://gitlab:{PORT}"
    kubectl("exec", "deploy/runner", "--", "gitlab-runner", "register", "--non-interactive", "--url", url,
            "--clone-url", url, "--token", json.loads(out)["token"], "--executor", "shell")
    # Several merge requests wait at once in the scenarios; one job at a time would make them time out
    kubectl("exec", "deploy/runner", "--", "sed", "-i", "s/^concurrent = .*/concurrent = 4/",
            "/etc/gitlab-runner/config.toml")


def up():
    subprocess.run(["kubectl", "create", "namespace", NAMESPACE], check=True)
    kubectl("apply", "-f", "-", stdin=MANIFEST)
    kubectl("rollout", "status", "deploy/runner", "--timeout=600s")
    print(f"Waiting for GitLab at {HOST}; it takes about five minutes", flush=True)
    wait_until_up()
    glab_login(root_token())
    register_runner()
    print("GitLab is up. For check.py:")
    print(f"export FORGE=gitlab GITLAB_HOST={HOST} GLAB_CONFIG_DIR={CONFIG / 'glab'}")


def down():
    subprocess.run(["kubectl", "delete", "namespace", NAMESPACE, "--wait=false"], check=True)


def main(args):
    if args == ["up"]:
        up()
    elif args == ["down"]:
        down()
    else:
        sys.exit(__doc__.splitlines()[0])


if __name__ == "__main__":
    main(sys.argv[1:])
