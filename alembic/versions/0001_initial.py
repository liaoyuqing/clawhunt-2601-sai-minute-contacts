"""initial minute review schema

Revision ID: 0001
Revises:
Create Date: frozen DDL generated from the ORM models

The DDL below is a frozen copy of the ORM schema, so later model changes
cannot silently alter this historical migration. The @@ token is replaced
with the configured schema name at run time.
"""
from __future__ import annotations

from alembic import op

from sai.schema import DB_SCHEMA

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

_UPGRADE_DDL = [
    'CREATE TABLE @@.enterprises (\n\tname VARCHAR(200) NOT NULL, \n\tid UUID NOT NULL, \n\torg_id UUID NOT NULL, \n\tsite_id UUID, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tcreated_by VARCHAR(128), \n\tupdated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tdeleted_at TIMESTAMP WITH TIME ZONE, \n\tPRIMARY KEY (id)\n)',
    'CREATE INDEX ix_@@_enterprises_org_id ON @@.enterprises (org_id)',
    'CREATE TABLE @@.contacts (\n\tenterprise_id UUID, \n\tname VARCHAR(120) NOT NULL, \n\ttitle VARCHAR(120) NOT NULL, \n\tphone VARCHAR(32) NOT NULL, \n\temail VARCHAR(200), \n\taliases JSONB NOT NULL, \n\tid UUID NOT NULL, \n\torg_id UUID NOT NULL, \n\tsite_id UUID, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tcreated_by VARCHAR(128), \n\tupdated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tdeleted_at TIMESTAMP WITH TIME ZONE, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(enterprise_id) REFERENCES @@.enterprises (id)\n)',
    'CREATE INDEX ix_@@_contacts_enterprise_id ON @@.contacts (enterprise_id)',
    'CREATE INDEX ix_@@_contacts_name ON @@.contacts (name)',
    'CREATE INDEX ix_@@_contacts_org_id ON @@.contacts (org_id)',
    'CREATE TABLE @@.leads (\n\tenterprise_id UUID, \n\towner_name VARCHAR(120) NOT NULL, \n\tid UUID NOT NULL, \n\torg_id UUID NOT NULL, \n\tsite_id UUID, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tcreated_by VARCHAR(128), \n\tupdated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tdeleted_at TIMESTAMP WITH TIME ZONE, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(enterprise_id) REFERENCES @@.enterprises (id)\n)',
    'CREATE INDEX ix_@@_leads_enterprise_id ON @@.leads (enterprise_id)',
    'CREATE INDEX ix_@@_leads_org_id ON @@.leads (org_id)',
    'CREATE TABLE @@.lead_contact_roles (\n\tlead_id UUID NOT NULL, \n\tcontact_id UUID NOT NULL, \n\torg_id UUID NOT NULL, \n\trole VARCHAR(120) NOT NULL, \n\tPRIMARY KEY (lead_id, contact_id), \n\tFOREIGN KEY(lead_id) REFERENCES @@.leads (id), \n\tFOREIGN KEY(contact_id) REFERENCES @@.contacts (id)\n)',
    'CREATE INDEX ix_@@_lead_contact_roles_org_id ON @@.lead_contact_roles (org_id)',
    'CREATE TABLE @@.lead_enterprises (\n\tlead_id UUID NOT NULL, \n\tenterprise_id UUID NOT NULL, \n\torg_id UUID NOT NULL, \n\tPRIMARY KEY (lead_id, enterprise_id), \n\tFOREIGN KEY(lead_id) REFERENCES @@.leads (id), \n\tFOREIGN KEY(enterprise_id) REFERENCES @@.enterprises (id)\n)',
    'CREATE INDEX ix_@@_lead_enterprises_org_id ON @@.lead_enterprises (org_id)',
    'CREATE TABLE @@.visits (\n\tlead_id UUID NOT NULL, \n\tid UUID NOT NULL, \n\torg_id UUID NOT NULL, \n\tsite_id UUID, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tcreated_by VARCHAR(128), \n\tupdated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tdeleted_at TIMESTAMP WITH TIME ZONE, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(lead_id) REFERENCES @@.leads (id)\n)',
    'CREATE INDEX ix_@@_visits_lead_id ON @@.visits (lead_id)',
    'CREATE INDEX ix_@@_visits_org_id ON @@.visits (org_id)',
    'CREATE TABLE @@.mask_person_map (\n\tvisit_id UUID NOT NULL, \n\tperson_ref VARCHAR(64) NOT NULL, \n\ttoken VARCHAR(128) NOT NULL, \n\treal_name VARCHAR(120) NOT NULL, \n\taliases JSONB NOT NULL, \n\tid UUID NOT NULL, \n\torg_id UUID NOT NULL, \n\tsite_id UUID, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tcreated_by VARCHAR(128), \n\tupdated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tdeleted_at TIMESTAMP WITH TIME ZONE, \n\tPRIMARY KEY (id), \n\tCONSTRAINT uq_mask_visit_person UNIQUE (visit_id, person_ref), \n\tFOREIGN KEY(visit_id) REFERENCES @@.visits (id)\n)',
    'CREATE INDEX ix_@@_mask_person_map_org_id ON @@.mask_person_map (org_id)',
    'CREATE INDEX ix_@@_mask_person_map_visit_id ON @@.mask_person_map (visit_id)',
    'CREATE TABLE @@.minutes (\n\tvisit_id UUID NOT NULL, \n\ttitle VARCHAR(200) NOT NULL, \n\tid UUID NOT NULL, \n\torg_id UUID NOT NULL, \n\tsite_id UUID, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tcreated_by VARCHAR(128), \n\tupdated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tdeleted_at TIMESTAMP WITH TIME ZONE, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(visit_id) REFERENCES @@.visits (id)\n)',
    'CREATE INDEX ix_@@_minutes_org_id ON @@.minutes (org_id)',
    'CREATE INDEX ix_@@_minutes_visit_id ON @@.minutes (visit_id)',
    'CREATE TABLE @@.minute_versions (\n\tminute_id UUID NOT NULL, \n\tversion_no INTEGER NOT NULL, \n\tcontent JSONB NOT NULL, \n\tcontact_bindings JSONB NOT NULL, \n\tid UUID NOT NULL, \n\torg_id UUID NOT NULL, \n\tsite_id UUID, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tcreated_by VARCHAR(128), \n\tupdated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tdeleted_at TIMESTAMP WITH TIME ZONE, \n\tPRIMARY KEY (id), \n\tCONSTRAINT uq_minute_version_no UNIQUE (minute_id, version_no), \n\tFOREIGN KEY(minute_id) REFERENCES @@.minutes (id)\n)',
    'CREATE INDEX ix_@@_minute_versions_minute_id ON @@.minute_versions (minute_id)',
    'CREATE INDEX ix_@@_minute_versions_org_id ON @@.minute_versions (org_id)',
]

_DOWNGRADE_DDL = [
    'DROP TABLE IF EXISTS "@@"."minute_versions" CASCADE',
    'DROP TABLE IF EXISTS "@@"."minutes" CASCADE',
    'DROP TABLE IF EXISTS "@@"."mask_person_map" CASCADE',
    'DROP TABLE IF EXISTS "@@"."visits" CASCADE',
    'DROP TABLE IF EXISTS "@@"."lead_enterprises" CASCADE',
    'DROP TABLE IF EXISTS "@@"."lead_contact_roles" CASCADE',
    'DROP TABLE IF EXISTS "@@"."leads" CASCADE',
    'DROP TABLE IF EXISTS "@@"."contacts" CASCADE',
    'DROP TABLE IF EXISTS "@@"."enterprises" CASCADE',
]



def _ddl(statement: str) -> str:
    return statement.replace("@@", DB_SCHEMA)


def upgrade() -> None:
    op.execute('CREATE SCHEMA IF NOT EXISTS "' + DB_SCHEMA + '"')
    for statement in _UPGRADE_DDL:
        op.execute(_ddl(statement))


def downgrade() -> None:
    for statement in _DOWNGRADE_DDL:
        op.execute(_ddl(statement))
