terraform {
  required_version = ">= 1.7.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

variable "aws_region" {
  type    = string
  default = "us-east-1"
}

variable "environment" {
  type    = string
  default = "staging"
}

provider "aws" {
  region = var.aws_region
}

resource "aws_vpc" "cloudforge" {
  cidr_block           = "10.20.0.0/16"
  enable_dns_hostnames = true
  tags = {
    Name        = "cloudforge-${var.environment}-vpc"
    Environment = var.environment
    ManagedBy   = "Terraform"
  }
}
