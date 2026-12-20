variable "hcloud_token" {
  type        = string
  sensitive   = true
  description = "API-Token des Hetzner-Projekts; nur als Umgebungsvariable TF_VAR_hcloud_token setzen"
}

variable "my_ip" {
  type        = string
  description = "Deine öffentliche IP mit /32, z. B. 203.0.113.7/32 (nur sie darf per SSH zugreifen)"
}

variable "server_type" {
  type        = string
  default     = "cpx32" # x86, 4 vCPU, 8 GB; cax31 (ARM, 16 GB), wenn bestellbar
  description = "Hetzner-Servertyp"
}

variable "location" {
  type        = string
  default     = "nbg1"
  description = "Rechenzentrum (nbg1, fsn1, hel1)"
}

variable "ssh_public_key_path" {
  type        = string
  default     = "~/.ssh/id_ed25519.pub"
  description = "Öffentlicher SSH-Schlüssel für den Benutzer deploy"
}

variable "domain" {
  type        = string
  default     = ""
  description = "Optionaler Hostname für den Ingress, z. B. threatlake.example.org"
}
