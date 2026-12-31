#!/bin/bash
# The cluster of the match: HolmesGPT's own recipe, without the monitoring that its other cases need.
# https://github.com/HolmesGPT/holmesgpt/blob/0.50.0/.github/actions/setup-kind-cluster/action.yml
set -euo pipefail

wait_for() {
  for _ in $(seq 60); do
    "$@" >/dev/null 2>&1 && return
    sleep 5
  done
  echo "Still missing after 5 minutes: $*" >&2
  return 1
}

[ "$(uname)" = Linux ] && sudo sysctl -q -w fs.inotify.max_user_instances=512 fs.inotify.max_user_watches=524288
kind create cluster --config=- <<YAML
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
networking:
  disableDefaultCNI: true
nodes:
- role: control-plane
  image: kindest/node:v1.35.0
  kubeadmConfigPatches:
  - |
    kind: KubeletConfiguration
    maxPods: 300
YAML

calico=https://raw.githubusercontent.com/projectcalico/calico/v3.31.3/manifests
kubectl create --filename=$calico/tigera-operator.yaml
wait_for kubectl get crd installations.operator.tigera.io
kubectl wait --for=condition=Established --timeout=120s crd/installations.operator.tigera.io
kubectl create --filename=- <<YAML
apiVersion: operator.tigera.io/v1
kind: Installation
metadata:
  name: default
spec:
  calicoNetwork:
    ipPools:
    - blockSize: 26
      cidr: 10.244.0.0/16
      encapsulation: IPIP
      natOutgoing: Enabled
      nodeSelector: all()
YAML
wait_for kubectl get daemonset calico-node --namespace=calico-system
kubectl wait --for=condition=Ready --timeout=600s pods --all --namespace=calico-system
kubectl wait --for=condition=Ready --timeout=300s nodes --all

kubectl apply --filename=https://github.com/kubernetes-sigs/metrics-server/releases/download/v0.7.2/components.yaml
kubectl patch deployment metrics-server --namespace=kube-system --type=json \
  --patch='[{"op": "add", "path": "/spec/template/spec/containers/0/args/-", "value": "--kubelet-insecure-tls"}]'
kubectl rollout status deployment/metrics-server --namespace=kube-system --timeout=300s

# It restarts while the cluster is young. A new pod starts to count from zero.
kubectl rollout restart deployment/tigera-operator --namespace=tigera-operator
kubectl rollout status deployment/tigera-operator --namespace=tigera-operator --timeout=300s

# Says that everything in this cluster may be deleted.
kubectl create namespace throwaway
