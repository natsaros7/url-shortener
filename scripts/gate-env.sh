# Sourced (`. scripts/gate-env.sh`) by the gate rows in .specs/steering/spec-rules.md §7, from the project root.
# On the Mac it pins the JDK named in .sdkmanrc and the factory Colima socket, because the shell's defaults are
# Java 17 and the stopped default profile; a missing pin fails the row rather than run it on the wrong JDK or VM.
# Elsewhere (the factory's Linux gate container) it pins nothing: the container's JAVA_HOME and DOCKER_HOST stay.
# POSIX sh: gates.py runs the rows with `sh -c`.
if [ "$(uname)" = Darwin ]; then
  gate_jdk=$(sed -n 's/^java=//p' .sdkmanrc | tr -d '\r')
  if [ -z "$gate_jdk" ] || [ ! -d "$HOME/.sdkman/candidates/java/$gate_jdk" ]; then
    echo "gate-env: JDK '${gate_jdk:-<no java= in .sdkmanrc>}' is not installed (sdk install java $gate_jdk)" >&2
    return 1
  fi
  if [ ! -S "$HOME/.colima/factory/docker.sock" ]; then
    echo "gate-env: Colima profile 'factory' is not running (colima start -p factory)" >&2
    return 1
  fi
  export JAVA_HOME="$HOME/.sdkman/candidates/java/$gate_jdk"
  export DOCKER_HOST="unix://$HOME/.colima/factory/docker.sock"
  unset gate_jdk
fi
# Testcontainers mounts this path into Ryuk: the socket as the Docker daemon sees it, not the client's.
export TESTCONTAINERS_DOCKER_SOCKET_OVERRIDE="${TESTCONTAINERS_DOCKER_SOCKET_OVERRIDE:-/var/run/docker.sock}"
