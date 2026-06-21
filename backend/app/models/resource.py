from enum import Enum
from typing import Any
from pydantic import BaseModel


class CanonicalField(str, Enum):
    resource_name = "resource_name"
    resource_type = "resource_type"
    region = "region"
    instance_type = "instance_type"
    count = "count"
    environment = "environment"
    availability_zone = "availability_zone"
    tags = "tags"


REQUIRED_FIELDS = {
    CanonicalField.resource_name,
    CanonicalField.resource_type,
    CanonicalField.region,
    CanonicalField.instance_type,
    CanonicalField.count,
    CanonicalField.environment,
}

# Alias table for fast-path header resolution before calling the LLM
HEADER_ALIASES: dict[str, str] = {
    "name": "resource_name",
    "resource name": "resource_name",
    "instance name": "resource_name",
    "vm name": "resource_name",
    "server name": "resource_name",
    "hostname": "resource_name",
    "type": "resource_type",
    "service": "resource_type",
    "resource type": "resource_type",
    "server type": "resource_type",
    "kind": "resource_type",
    "resource": "resource_type",
    "region": "region",
    "aws region": "region",
    "location": "region",
    "cloud region": "region",
    "geography": "region",
    "geo": "region",
    "instance type": "instance_type",
    "size": "instance_type",
    "tier": "instance_type",
    "sku": "instance_type",
    "flavor": "instance_type",
    "machine type": "instance_type",
    "vm size": "instance_type",
    "count": "count",
    "quantity": "count",
    "num": "count",
    "number": "count",
    "qty": "count",
    "replicas": "count",
    "instances": "count",
    "environment": "environment",
    "env": "environment",
    "stage": "environment",
    "deployment": "environment",
    "az": "availability_zone",
    "zone": "availability_zone",
    "availability zone": "availability_zone",
    "availability_zone": "availability_zone",
    "tags": "tags",
    "labels": "tags",
    "metadata": "tags",
    "annotations": "tags",
}


class StandardizedResource(BaseModel):
    id: str
    resource_name: str
    resource_type: str
    region: str
    instance_type: str
    count: int
    environment: str
    availability_zone: str | None = None
    tags: dict[str, str] = {}
    duplicate: bool = False
