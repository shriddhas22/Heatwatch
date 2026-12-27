"""Request schemas exposed by the API package."""
from typing import Optional
from pydantic import BaseModel


class LoginRequest(BaseModel):
	email: str
	password: str


class AdvisoryGenerateRequest(BaseModel):
	region: str
	target_stakeholder: str
	language: str = "en"
	reading_level: Optional[str] = "normal"
	severity: str
	advisory_type: Optional[str] = "heatwave"


class AdvisoryApprovalRequest(BaseModel):
	action: str
	comment: Optional[str] = None
	reason: Optional[str] = None
"""API Schemas"""
