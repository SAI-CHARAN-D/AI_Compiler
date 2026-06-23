"""Intermediate Representation (IR) module for the AI Compiler.

Defines domain-agnostic schemas for fields, entities, relationships,
pages, roles, permissions, and business rules, utilizing Pydantic v2
for validation and model constraints.
"""

import re
from typing import List, Optional, Literal
from pydantic import BaseModel, Field as PydanticField, field_validator, model_validator

IDENTIFIER_REGEX = re.compile(r'^[a-zA-Z_][a-zA-Z0-9_]*$')
FK_REGEX = re.compile(r'^FK->([a-zA-Z_][a-zA-Z0-9_]*)\.([a-zA-Z_][a-zA-Z0-9_]*)$')

# Valid base database types for field definitions
VALID_TYPES = {"string", "integer", "float", "boolean", "datetime", "date", "text", "json", "binary"}

# Coercion map: LLM sometimes outputs these — remap to valid types silently
TYPE_ALIASES = {
    "time": "datetime",
    "timestamp": "datetime",
    "decimal": "float",
    "number": "float",
    "numeric": "float",
    "varchar": "string",
    "char": "string",
    "enum": "string",
    "uuid": "string",
    "bigint": "integer",
    "smallint": "integer",
    "int": "integer",
    "bool": "boolean",
    "blob": "binary",
    "longtext": "text",
    "mediumtext": "text",
    "clob": "text",
}


class Field(BaseModel):
    """Represents an attribute/column within an Entity."""
    name: str
    type: str
    constraints: List[str] = PydanticField(default_factory=list)

    @field_validator('name')
    @classmethod
    def validate_name(cls, v: str) -> str:
        if not IDENTIFIER_REGEX.match(v):
            raise ValueError(
                f"Invalid field name '{v}': must be a valid identifier "
                "(alphanumeric/underscore, starting with a letter or underscore)."
            )
        return v

    @field_validator('type')
    @classmethod
    def validate_type(cls, v: str) -> str:
        v_lower = v.lower()
        # Remap known aliases before validating
        v_lower = TYPE_ALIASES.get(v_lower, v_lower)
        if v_lower not in VALID_TYPES:
            raise ValueError(f"Invalid field type '{v}': must be one of {VALID_TYPES}.")
        return v_lower

    @field_validator('constraints')
    @classmethod
    def validate_constraints(cls, v: List[str]) -> List[str]:
        for c in v:
            c_upper = c.upper()
            if c_upper in {"PK", "NOT NULL", "UNIQUE"}:
                continue
            if c.startswith("FK->"):
                match = FK_REGEX.match(c)
                if not match:
                    raise ValueError(f"Invalid foreign key constraint format '{c}'. Must match 'FK->Entity.field'.")
                continue
            raise ValueError(f"Unsupported constraint '{c}'. Supported values: PK, NOT NULL, UNIQUE, FK->Entity.field.")
        return v


class Entity(BaseModel):
    """Represents a domain object / database table."""
    name: str
    fields: List[Field]

    @field_validator('name')
    @classmethod
    def validate_name(cls, v: str) -> str:
        if not IDENTIFIER_REGEX.match(v):
            raise ValueError(f"Invalid entity name '{v}': must be a valid identifier.")
        return v

    @field_validator('fields')
    @classmethod
    def validate_fields(cls, v: List[Field]) -> List[Field]:
        if not v:
            raise ValueError("Entity must have at least one field.")
        field_names = set()
        for f in v:
            if f.name in field_names:
                raise ValueError(f"Duplicate field name '{f.name}' in entity.")
            field_names.add(f.name)
        return v


class Relationship(BaseModel):
    """Represents a connection between two Entities."""
    from_entity: str
    to_entity: str
    kind: Literal["1-1", "1-N", "N-N"]
    fk_field: Optional[str] = None

    @field_validator('from_entity', 'to_entity')
    @classmethod
    def validate_entity_name(cls, v: str) -> str:
        if not IDENTIFIER_REGEX.match(v):
            raise ValueError(f"Invalid entity name '{v}': must be a valid identifier.")
        return v

    @field_validator('fk_field')
    @classmethod
    def validate_fk_field(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not IDENTIFIER_REGEX.match(v):
            raise ValueError(f"Invalid foreign key field name '{v}': must be a valid identifier.")
        return v


class Page(BaseModel):
    """Represents an application page/view definition."""
    name: str
    type: Literal["list", "detail", "form", "dashboard"]
    entity: Optional[str] = None

    @field_validator('name')
    @classmethod
    def validate_name(cls, v: str) -> str:
        if not IDENTIFIER_REGEX.match(v):
            raise ValueError(f"Invalid page name '{v}': must be a valid identifier.")
        return v

    @field_validator('entity')
    @classmethod
    def validate_entity(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not IDENTIFIER_REGEX.match(v):
            raise ValueError(f"Invalid entity name '{v}' on page: must be a valid identifier.")
        return v


class Role(BaseModel):
    """Represents a user role within the system RBAC config."""
    name: str

    @field_validator('name')
    @classmethod
    def validate_name(cls, v: str) -> str:
        if not IDENTIFIER_REGEX.match(v):
            raise ValueError(f"Invalid role name '{v}': must be a valid identifier.")
        return v


class Permission(BaseModel):
    """Represents permission settings linked to a role."""
    role: str
    action: str
    resource: str

    @field_validator('role')
    @classmethod
    def validate_role(cls, v: str) -> str:
        if not IDENTIFIER_REGEX.match(v):
            raise ValueError(f"Invalid role name '{v}' in permission.")
        return v

    @field_validator('action', 'resource')
    @classmethod
    def validate_non_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Field cannot be empty or whitespace.")
        return v.strip()


class Rule(BaseModel):
    """Represents custom validation or conditional business rule logic."""
    subject: str
    action: str
    object: str
    condition: str

    @field_validator('subject', 'action', 'object', 'condition')
    @classmethod
    def validate_non_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Field cannot be empty or whitespace.")
        return v.strip()


class IR(BaseModel):
    """Root Intermediate Representation object holding the compiled application specification."""
    domain: str
    entities: List[Entity]
    relationships: List[Relationship]
    roles: List[Role]
    permissions: List[Permission]
    pages: List[Page]
    rules: List[Rule]

    @field_validator('domain')
    @classmethod
    def validate_domain(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Domain cannot be empty.")
        return v.strip()

    @model_validator(mode="after")
    def validate_referential_integrity(self) -> 'IR':
        entity_map = {e.name: e for e in self.entities}
        role_names = {r.name for r in self.roles}

        # Check duplicate entity names
        seen_entities = set()
        for e in self.entities:
            if e.name in seen_entities:
                raise ValueError(f"Duplicate entity name: '{e.name}'")
            seen_entities.add(e.name)

        # Check duplicate role names
        seen_roles = set()
        for r in self.roles:
            if r.name in seen_roles:
                raise ValueError(f"Duplicate role name: '{r.name}'")
            seen_roles.add(r.name)

        # Check duplicate page names
        seen_pages = set()
        for p in self.pages:
            if p.name in seen_pages:
                raise ValueError(f"Duplicate page name: '{p.name}'")
            seen_pages.add(p.name)

        # 1. Validate relationships referential integrity
        for rel in self.relationships:
            if rel.from_entity not in entity_map:
                raise ValueError(f"Relationship from_entity '{rel.from_entity}' does not exist in entities.")
            if rel.to_entity not in entity_map:
                raise ValueError(f"Relationship to_entity '{rel.to_entity}' does not exist in entities.")
            
            # Validate fk_field if provided
            if rel.fk_field:
                from_entity_fields = {f.name for f in entity_map[rel.from_entity].fields}
                to_entity_fields = {f.name for f in entity_map[rel.to_entity].fields}
                if rel.fk_field not in from_entity_fields and rel.fk_field not in to_entity_fields:
                    raise ValueError(
                        f"Relationship fk_field '{rel.fk_field}' does not exist in "
                        f"either '{rel.from_entity}' or '{rel.to_entity}'."
                    )

        # 2. Validate FK constraints in Fields match actual entities and fields
        for entity in self.entities:
            for field in entity.fields:
                for constraint in field.constraints:
                    if constraint.startswith("FK->"):
                        match = FK_REGEX.match(constraint)
                        if match:
                            target_entity_name = match.group(1)
                            target_field_name = match.group(2)
                            if target_entity_name not in entity_map:
                                raise ValueError(
                                    f"Field '{entity.name}.{field.name}' references non-existent entity '{target_entity_name}'."
                                )
                            target_fields = {f.name for f in entity_map[target_entity_name].fields}
                            if target_field_name not in target_fields:
                                raise ValueError(
                                    f"Field '{entity.name}.{field.name}' references non-existent field '{target_field_name}' "
                                    f"on entity '{target_entity_name}'."
                                )

        # 3. Validate pages referential integrity
        for page in self.pages:
            if page.entity is not None and page.entity not in entity_map:
                raise ValueError(f"Page '{page.name}' references non-existent entity '{page.entity}'.")

        # 4. Validate permissions referential integrity
        for perm in self.permissions:
            if perm.role not in role_names:
                raise ValueError(f"Permission role '{perm.role}' does not exist in roles.")

        return self

    @classmethod
    def example_crm(cls) -> 'IR':
        """Returns a fully populated, validated IR instance representing a Customer Relationship Management system."""
        return cls(
            domain="Customer Relationship Management (CRM)",
            entities=[
                Entity(
                    name="Agent",
                    fields=[
                        Field(name="id", type="integer", constraints=["PK", "NOT NULL"]),
                        Field(name="name", type="string", constraints=["NOT NULL"]),
                        Field(name="email", type="string", constraints=["NOT NULL", "UNIQUE"]),
                    ]
                ),
                Entity(
                    name="Customer",
                    fields=[
                        Field(name="id", type="integer", constraints=["PK", "NOT NULL"]),
                        Field(name="name", type="string", constraints=["NOT NULL"]),
                        Field(name="email", type="string", constraints=["NOT NULL", "UNIQUE"]),
                        Field(name="assigned_agent_id", type="integer", constraints=["FK->Agent.id"]),
                    ]
                ),
                Entity(
                    name="Interaction",
                    fields=[
                        Field(name="id", type="integer", constraints=["PK", "NOT NULL"]),
                        Field(name="customer_id", type="integer", constraints=["NOT NULL", "FK->Customer.id"]),
                        Field(name="notes", type="text"),
                        Field(name="created_at", type="datetime", constraints=["NOT NULL"]),
                    ]
                )
            ],
            relationships=[
                Relationship(from_entity="Agent", to_entity="Customer", kind="1-N", fk_field="assigned_agent_id"),
                Relationship(from_entity="Customer", to_entity="Interaction", kind="1-N", fk_field="customer_id")
            ],
            roles=[
                Role(name="Administrator"),
                Role(name="SalesAgent")
            ],
            permissions=[
                Permission(role="Administrator", action="manage", resource="Customer"),
                Permission(role="Administrator", action="manage", resource="Interaction"),
                Permission(role="SalesAgent", action="read", resource="Customer"),
                Permission(role="SalesAgent", action="create", resource="Interaction")
            ],
            pages=[
                Page(name="CustomerList", type="list", entity="Customer"),
                Page(name="CustomerDetail", type="detail", entity="Customer"),
                Page(name="InteractionForm", type="form", entity="Interaction"),
                Page(name="CRM_Dashboard", type="dashboard", entity=None)
            ],
            rules=[
                Rule(subject="SalesAgent", action="create", object="Interaction", condition="customer.assigned_agent_id == user.id"),
                Rule(subject="SalesAgent", action="read", object="Customer", condition="customer.assigned_agent_id == user.id")
            ]
        )

    @classmethod
    def example_recipes(cls) -> 'IR':
        """Returns a fully populated, validated IR instance representing a Recipe Sharing Application."""
        return cls(
            domain="Recipe Sharing App",
            entities=[
                Entity(
                    name="User",
                    fields=[
                        Field(name="id", type="integer", constraints=["PK", "NOT NULL"]),
                        Field(name="username", type="string", constraints=["NOT NULL", "UNIQUE"]),
                        Field(name="email", type="string", constraints=["NOT NULL"]),
                    ]
                ),
                Entity(
                    name="Recipe",
                    fields=[
                        Field(name="id", type="integer", constraints=["PK", "NOT NULL"]),
                        Field(name="title", type="string", constraints=["NOT NULL"]),
                        Field(name="instructions", type="text", constraints=["NOT NULL"]),
                        Field(name="author_id", type="integer", constraints=["NOT NULL", "FK->User.id"]),
                    ]
                ),
                Entity(
                    name="Comment",
                    fields=[
                        Field(name="id", type="integer", constraints=["PK", "NOT NULL"]),
                        Field(name="recipe_id", type="integer", constraints=["NOT NULL", "FK->Recipe.id"]),
                        Field(name="author_id", type="integer", constraints=["NOT NULL", "FK->User.id"]),
                        Field(name="content", type="text", constraints=["NOT NULL"]),
                    ]
                )
            ],
            relationships=[
                Relationship(from_entity="User", to_entity="Recipe", kind="1-N", fk_field="author_id"),
                Relationship(from_entity="Recipe", to_entity="Comment", kind="1-N", fk_field="recipe_id"),
                Relationship(from_entity="User", to_entity="Comment", kind="1-N", fk_field="author_id")
            ],
            roles=[
                Role(name="Member"),
                Role(name="Moderator")
            ],
            permissions=[
                Permission(role="Member", action="create", resource="Recipe"),
                Permission(role="Member", action="create", resource="Comment"),
                Permission(role="Moderator", action="delete", resource="Comment")
            ],
            pages=[
                Page(name="RecipeList", type="list", entity="Recipe"),
                Page(name="RecipeDetail", type="detail", entity="Recipe"),
                Page(name="RecipeForm", type="form", entity="Recipe"),
                Page(name="CommunityDashboard", type="dashboard", entity=None)
            ],
            rules=[
                Rule(subject="Member", action="update", object="Recipe", condition="recipe.author_id == user.id"),
                Rule(subject="Member", action="delete", object="Comment", condition="comment.author_id == user.id")
            ]
        )


if __name__ == "__main__":
    import json
    
    print("=== CRM Domain Example ===")
    crm_ir = IR.example_crm()
    print(crm_ir.model_dump_json(indent=2))
    
    print("\n=== Recipe Sharing Domain Example ===")
    recipes_ir = IR.example_recipes()
    print(recipes_ir.model_dump_json(indent=2))
