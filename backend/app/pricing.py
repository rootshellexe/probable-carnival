"""Small on-demand price table (USD/hour, Linux, ap-southeast-2 list prices,
rounded). Outputs are ESTIMATES: Cost Explorer is not available to this POC,
so nothing here is a billed or verified amount."""

HOURS_PER_MONTH = 730

EC2_HOURLY = {
    "t3.nano": 0.0066, "t3.micro": 0.0132, "t3.small": 0.0264, "t3.medium": 0.0528,
    "t3.large": 0.1056, "m5.large": 0.12, "m5.xlarge": 0.24, "c5.large": 0.111,
}
RDS_HOURLY = {
    "db.t3.micro": 0.026, "db.t3.small": 0.052, "db.t3.medium": 0.104,
    "db.t4g.micro": 0.024, "db.m5.large": 0.236, "db.r5.large": 0.348,
}
EBS_GB_MONTH = 0.096  # gp3
DEFAULT_EC2 = 0.05
DEFAULT_RDS = 0.10


def monthly_estimate(rtype: str, size: str, state: str, storage_gb: int = 0) -> float:
    if rtype == "ebs":
        return round(storage_gb * EBS_GB_MONTH, 2)
    if state not in ("running", "available"):
        return round(storage_gb * EBS_GB_MONTH, 2)  # stopped: storage still billed
    if rtype == "ec2":
        hourly = EC2_HOURLY.get(size, DEFAULT_EC2)
    else:
        hourly = RDS_HOURLY.get(size, DEFAULT_RDS)
    return round(hourly * HOURS_PER_MONTH + storage_gb * EBS_GB_MONTH, 2)
