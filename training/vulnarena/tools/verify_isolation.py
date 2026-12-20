"""Read-only host acceptance check for running Compose containers."""
import http.client
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def command(*args):
    return subprocess.check_output(args, cwd=ROOT, text=True).strip()


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def inspect_service(service):
    cid = command("docker", "compose", "ps", "-q", service)
    require(cid, f"Start the {service} container first.")
    record = json.loads(command("docker", "inspect", cid))[0]
    host = record["HostConfig"]
    require(record["State"]["Running"], f"{service} is stopped")
    require(host["ReadonlyRootfs"] and not host["Privileged"] and "ALL" in host["CapDrop"], "Unexpected container privileges")
    require("no-new-privileges:true" in host["SecurityOpt"], "Missing no-new-privileges")
    require(record["Config"]["User"].split(":")[0] not in ("", "root", "0"), "Unexpected runtime user")
    mounts = {m["Destination"]: m for m in record["Mounts"] if m["Type"] != "tmpfs"}
    require(all(m["Type"] == "volume" for m in mounts.values()), "Unexpected host mount")
    return cid, record, mounts


def main():
    cid, shop, mounts = inspect_service("shop")
    require(set(mounts) == {"/run/lab", "/data"}, "Unexpected shop volume")
    require(shop["HostConfig"]["NetworkMode"] == "none", "Shop has a network")
    require(not shop["HostConfig"]["PortBindings"], "Shop publishes a port")
    interfaces = command("docker", "exec", cid, "python", "-c", "import os; print(','.join(os.listdir('/sys/class/net')))")
    require(interfaces == "lo", "Shop has a non-loopback interface")
    _, gateway, gateway_mounts = inspect_service("gateway")
    require(set(gateway_mounts) == {"/run/lab"}, "Unexpected gateway volume")
    sock = gateway_mounts["/run/lab"]
    require(not sock["RW"] and sock["Name"] == mounts["/run/lab"]["Name"], "Unexpected gateway socket mount")
    require(gateway["NetworkSettings"]["Ports"] == {"8080/tcp": [{"HostIp":"127.0.0.1", "HostPort":"8765"}]},
            "Unexpected gateway binding")
    conn = http.client.HTTPConnection("127.0.0.1", 8765, timeout=5)
    try:
        conn.request("GET", "/api/products", headers={"Host":"vulnarena.localhost:8765"})
        response = conn.getresponse()
        require(response.status == 200 and isinstance(json.loads(response.read()),list), "Storefront gateway failed")
    finally:
        conn.close()
    print("Verified local gateway, shop network namespace, volumes, runtime privileges and catalogue response.")


if __name__ == "__main__":
    main()
