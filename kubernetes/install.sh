#!/bin/bash

set -e

OS="$(uname)"

setup_brew_env() {
    if [ "$OS" = "Darwin" ]; then
        if [ -x /opt/homebrew/bin/brew ]; then
            eval "$(/opt/homebrew/bin/brew shellenv)" # Apple Silicon
        elif [ -x /usr/local/bin/brew ]; then
            eval "$(/usr/local/bin/brew shellenv)" # Intel
        fi
    elif [ "$OS" = "Linux" ]; then
        if [ -x "$HOME/.linuxbrew/bin/brew" ]; then
            eval "$("$HOME"/.linuxbrew/bin/brew shellenv)"
        elif [ -x /home/linuxbrew/.linuxbrew/bin/brew ]; then
            eval "$(/home/linuxbrew/.linuxbrew/bin/brew shellenv)"
        fi
    fi
}

KUBERNETES_MINOR="${KUBERNETES_MINOR:-v1.34}"

install_kubernetes_ubuntu() {
    echo "Installing Kubernetes (kubectl) on Ubuntu..."

    sudo apt update
    sudo apt install -y apt-transport-https ca-certificates curl gpg

    # apt.kubernetes.io and apt-key are gone; use pkgs.k8s.io with a keyring
    sudo mkdir -p -m 755 /etc/apt/keyrings
    curl -fsSL "https://pkgs.k8s.io/core:/stable:/${KUBERNETES_MINOR}/deb/Release.key" |
        sudo gpg --dearmor --yes -o /etc/apt/keyrings/kubernetes-apt-keyring.gpg
    echo "deb [signed-by=/etc/apt/keyrings/kubernetes-apt-keyring.gpg] https://pkgs.k8s.io/core:/stable:/${KUBERNETES_MINOR}/deb/ /" |
        sudo tee /etc/apt/sources.list.d/kubernetes.list >/dev/null
    sudo apt update
    sudo apt install -y kubectl
}

install_kubernetes_macos() {
    echo "Installing Kubernetes (kubectl) on macOS..."
    brew install kubectl
}

install_minikube() {
    echo "Installing Minikube..."

    if [ "$OS" = "Linux" ]; then
        if command -v minikube >/dev/null 2>&1; then
            echo "minikube already installed"
            return
        fi
        tmp="$(mktemp)"
        curl -fLo "$tmp" https://storage.googleapis.com/minikube/releases/latest/minikube-linux-amd64
        sudo install -m 0755 "$tmp" /usr/local/bin/minikube
        rm -f "$tmp"
    elif [ "$OS" = "Darwin" ]; then
        brew install minikube
    fi
}

setup_kubernetes_completions() {
    echo "Setting up Kubernetes (kubectl) Zsh completions..."

    mkdir -p "$HOME/.kubernetes/completions"

    if command -v kubectl >/dev/null 2>&1; then
        kubectl completion zsh >"$HOME/.kubernetes/completions/_kubectl"
    fi
}

verify_installation() {
    echo "Verifying Kubernetes installation..."

    if command -v kubectl >/dev/null 2>&1; then
        echo "kubectl is installed: $(kubectl version --client)"
    else
        echo "kubectl installation failed!"
        exit 1
    fi

    if command -v minikube >/dev/null 2>&1; then
        echo "minikube is installed: $(minikube version)"
    else
        echo "minikube installation failed!"
        exit 1
    fi

    echo "All Kubernetes components are installed successfully!"
}

setup_brew_env
case "$OS" in
Linux)
    if grep -qi "ubuntu" /etc/os-release; then
        install_kubernetes_ubuntu
    else
        echo "Unsupported Linux distribution."
        exit 1
    fi
    ;;
Darwin)
    install_kubernetes_macos
    ;;
*)
    echo "Unsupported OS: $OS"
    exit 1
    ;;
esac

install_minikube
setup_kubernetes_completions
verify_installation
