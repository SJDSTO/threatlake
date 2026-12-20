output "ipv4" {
  description = "Öffentliche IPv4-Adresse des Servers"
  value       = hcloud_server.node.ipv4_address
}
