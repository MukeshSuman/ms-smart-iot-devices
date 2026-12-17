"""Find new devices: names and keys from the Tuya cloud, addresses from the home network."""

import asyncio
import ipaddress
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

import tinytuya

TUYA_PORT = 6668
VERSIONS = ("3.5", "3.4", "3.3")
REGION = "in"
MAX_HOSTS = 1024
# Countdown DPs start at 7 on most multi-switch devices and at 9 on the others.
TIMER_STARTS = (7, 9)


class DiscoveryError(Exception):
    """Shown to the user, so messages must never contain keys."""


@dataclass(frozen=True)
class Found:
    tuya_id: str
    name: str
    ip: str
    version: str
    dp_map: dict[str, dict[str, str | None]]
    key: str = field(repr=False)


class Discovery(ABC):
    @abstractmethod
    async def find(self, access_id: str, secret: str, skip_ips: set[str]) -> list[Found]: ...


def detect_dps(dps: dict[str, Any]) -> dict[str, dict[str, str | None]]:
    """Work out which DPs are switches and which are their countdowns."""
    switches = []
    for number in range(1, 7):
        if not isinstance(dps.get(str(number)), bool):
            break
        switches.append(number)
    start = next((s for s in TIMER_STARTS if type(dps.get(str(s))) is int), None)
    result: dict[str, dict[str, str | None]] = {}
    for number in switches:
        timer = str(start + number - 1) if start else None
        has_timer = timer is not None and type(dps.get(timer)) is int
        result[str(number)] = {"switch": str(number), "timer": timer if has_timer else None}
    return result


class TuyaDiscovery(Discovery):
    def __init__(self, subnet: str) -> None:
        self._subnet = subnet

    async def find(self, access_id: str, secret: str, skip_ips: set[str]) -> list[Found]:
        devices = await asyncio.to_thread(self._cloud_devices, access_id, secret)
        ips = [ip for ip in await self._scan() if ip not in skip_ips]
        if not ips:
            raise DiscoveryError(
                "Wi-Fi par koi naya switch nahi mila. Switch ON hai aur isi Wi-Fi par hai?"
            )
        return await asyncio.to_thread(self._match, devices, ips)

    def _cloud_devices(self, access_id: str, secret: str) -> list[dict[str, Any]]:
        try:
            cloud = tinytuya.Cloud(apiRegion=REGION, apiKey=access_id, apiSecret=secret)
            reply = {} if cloud.error else cloud.getdevices(verbose=True)
        except Exception as exc:  # network errors and malformed replies of many types
            raise DiscoveryError(f"Tuya se baat nahi ho payi ({type(exc).__name__}).") from None
        if cloud.error:
            raise DiscoveryError(
                "Tuya login nahi hua. Access ID aur Access Secret dobara copy karo."
            )
        devices = [d for d in reply.get("result", []) if d.get("local_key")]
        if not devices:
            reason = f" ({reply['msg']})" if reply.get("msg") else ""
            raise DiscoveryError(f"Tuya project mein koi device nahi mila{reason}.")
        return devices

    async def _scan(self) -> list[str]:
        try:
            network = ipaddress.ip_network(self._subnet, strict=False)
        except ValueError:
            raise DiscoveryError("Set LAN_SUBNET in .env, e.g. 192.168.1.0/24") from None
        if not network.is_private or network.num_addresses > MAX_HOSTS:
            raise DiscoveryError("LAN_SUBNET must be a home network of at most 1024 addresses")

        async def is_open(ip: str) -> bool:
            try:
                async with asyncio.timeout(2):
                    _, writer = await asyncio.open_connection(ip, TUYA_PORT)
            except (OSError, TimeoutError):
                return False
            writer.close()
            return True

        hosts = [str(ip) for ip in network.hosts()]
        answers = await asyncio.gather(*(is_open(ip) for ip in hosts))
        return [ip for ip, found in zip(hosts, answers, strict=True) if found]

    def _match(self, devices: list[dict[str, Any]], ips: list[str]) -> list[Found]:
        """A device only answers to its own key, so a good reply proves id, key and version."""
        found = []
        for device in devices:
            for ip in ips:
                match = self._try(device, ip)
                if match:
                    found.append(match)
                    ips = [other for other in ips if other != ip]
                    break
        if not found:
            raise DiscoveryError("Switch Wi-Fi par dikha, par connect nahi hua. Dobara try karo.")
        return found

    def _try(self, device: dict[str, Any], ip: str) -> Found | None:
        for version in VERSIONS:
            connection = tinytuya.Device(
                device["id"], ip, device["local_key"], version=float(version)
            )
            connection.set_socketTimeout(3)
            connection.set_socketRetryLimit(1)
            try:
                dps = (connection.status() or {}).get("dps") or {}
            except Exception:  # a wrong version fails in many ways
                dps = {}
            finally:
                connection.close()
            dp_map = detect_dps(dps)
            if dp_map:
                return Found(
                    tuya_id=device["id"],
                    name=device.get("name") or "Smart Switch",
                    ip=ip,
                    version=version,
                    dp_map=dp_map,
                    key=device["local_key"],
                )
        return None


class SimDiscovery(Discovery):
    """Pretends to find one more 4-switch device."""

    async def find(self, access_id: str, secret: str, skip_ips: set[str]) -> list[Found]:
        await asyncio.sleep(1)
        if access_id == "wrong":
            raise DiscoveryError("Tuya login nahi hua (simulator).")
        dps = {**{str(n): False for n in range(1, 5)}, **{str(n): 0 for n in range(7, 11)}}
        return [Found("sim-2", "4Node Smart Switch", "192.0.2.2", "3.5", detect_dps(dps), "sim")]
