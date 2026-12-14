// Turning each node's interfaces into networks: interfaces on the same IPv4 /24 are one network.
// Loopback and link-local addresses are left out: they join no two nodes.

const usable = address => /^\d+\.\d+\.\d+\.\d+$/.test(address) && !address.startsWith("127.") && !address.startsWith("169.254.");

/**
 * The networks among `nodes` (`[{ hostname, rank, interfaces, rdma_interface }]`), sorted by
 * subnet: `[{ subnet, members: [{ node, name, address, type, rdma, speed }] }]`.
 */
export function networks(nodes) {
  const bySubnet = new Map();
  for (const node of nodes) {
    for (const item of node.interfaces || []) {
      for (const address of item.ip_addresses || []) {
        if (!usable(address)) continue;
        const subnet = address.split(".").slice(0, 3).join(".") + ".0/24";
        if (!bySubnet.has(subnet)) bySubnet.set(subnet, []);
        bySubnet.get(subnet).push({
          node: `rank ${node.rank} (${node.hostname})`, rank: node.rank, name: item.name, address,
          type: item.interface_type || "unknown", rdma: node.rdma_interface === item.name, speed: item.link_speed_mbps ?? null,
        });
      }
    }
  }
  return [...bySubnet].sort(([left], [right]) => left.localeCompare(right)).map(([subnet, members]) => ({ subnet, members }));
}
