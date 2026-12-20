# OPTIONAL und für später: ein Cloud-Server bei Hetzner für eine öffentliche Demo.
# Lokal brauchst du Terraform NICHT – dort ersetzt die Multipass-VM (infra/local-vm) den Server.
# Ohne "terraform apply" wird nichts bestellt und nichts kostet Geld.

provider "hcloud" {
  token = var.hcloud_token
}

resource "hcloud_ssh_key" "me" {
  name       = "threatlake"
  public_key = file(pathexpand(var.ssh_public_key_path))
}

# Nur SSH von deiner IP, HTTP/HTTPS für alle; die Kubernetes-API (6443) bleibt zu.
resource "hcloud_firewall" "node" {
  name = "threatlake"

  rule {
    direction  = "in"
    protocol   = "tcp"
    port       = "22"
    source_ips = [var.my_ip]
  }
  rule {
    direction  = "in"
    protocol   = "tcp"
    port       = "80"
    source_ips = ["0.0.0.0/0", "::/0"]
  }
  rule {
    direction  = "in"
    protocol   = "tcp"
    port       = "443"
    source_ips = ["0.0.0.0/0", "::/0"]
  }
}

resource "hcloud_server" "node" {
  name         = "threatlake-1"
  server_type  = var.server_type
  image        = "ubuntu-24.04"
  location     = var.location
  ssh_keys     = [hcloud_ssh_key.me.id]
  firewall_ids = [hcloud_firewall.node.id]
  labels       = { project = "threatlake" }

  # Derselbe Benutzer "deploy" wie in der lokalen VM (infra/local-vm/cloud-init.yaml.tpl)
  user_data = templatefile("${path.module}/cloud-init.yaml.tftpl", {
    ssh_public_key = trimspace(file(pathexpand(var.ssh_public_key_path)))
  })
}

# Inventar für Ansible: danach genügt "make ansible"
resource "local_file" "inventory" {
  filename        = "${path.module}/../ansible/inventory.ini"
  file_permission = "0600"
  content         = <<-EOT
    [k3s]
    threatlake ansible_host=${hcloud_server.node.ipv4_address} ansible_user=deploy

    [k3s:vars]
    deploy_host=${var.domain != "" ? var.domain : hcloud_server.node.ipv4_address}
  EOT
}
