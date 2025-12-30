# CRM Database Schema

Reference schema for the Agentic CRM system running on Postgres (Docker).

**Database:** `crm_db` @ `localhost:5432`  
**PostgreSQL Version:** 15.14

---

## Core Entities

### users
CRM users including sales reps, managers, and support agents.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| user_id | UUID | PK, DEFAULT gen_random_uuid() | Unique user identifier |
| username | VARCHAR(100) | NOT NULL, UNIQUE | Login username |
| email | VARCHAR(255) | NOT NULL, UNIQUE | User email |
| first_name | VARCHAR(100) | | First name |
| last_name | VARCHAR(100) | | Last name |
| full_name | VARCHAR(200) | GENERATED | Full name (first + last) |
| title | VARCHAR(100) | | Job title |
| department | VARCHAR(100) | | Department |
| phone | VARCHAR(50) | | Office phone |
| mobile | VARCHAR(50) | | Mobile phone |
| manager_id | UUID | FK → users.user_id | Manager reference |
| role | VARCHAR(50) | | User role |
| is_active | BOOLEAN | DEFAULT true | Active status |
| last_login | TIMESTAMPTZ | | Last login time |
| created_at | TIMESTAMPTZ | DEFAULT now() | Record creation |
| updated_at | TIMESTAMPTZ | DEFAULT now() | Last update |

### accounts
Customer accounts, partners, and other organizations.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| account_id | UUID | PK, DEFAULT gen_random_uuid() | Unique account identifier |
| account_name | VARCHAR(255) | NOT NULL | Company name |
| account_number | VARCHAR(50) | UNIQUE | Account number |
| account_type | VARCHAR(50) | | Type (Customer, Partner, etc.) |
| industry | VARCHAR(100) | | Industry sector |
| annual_revenue | NUMERIC(15,2) | | Annual revenue |
| employee_count | INTEGER | | Number of employees |
| website | VARCHAR(255) | | Company website |
| phone | VARCHAR(50) | | Main phone |
| fax | VARCHAR(50) | | Fax number |
| email | VARCHAR(255) | | Primary email |
| billing_street | VARCHAR(255) | | Billing address street |
| billing_city | VARCHAR(100) | | Billing city |
| billing_state | VARCHAR(50) | | Billing state |
| billing_postal_code | VARCHAR(20) | | Billing postal code |
| billing_country | VARCHAR(100) | | Billing country |
| shipping_street | VARCHAR(255) | | Shipping address street |
| shipping_city | VARCHAR(100) | | Shipping city |
| shipping_state | VARCHAR(50) | | Shipping state |
| shipping_postal_code | VARCHAR(20) | | Shipping postal code |
| shipping_country | VARCHAR(100) | | Shipping country |
| description | TEXT | | Account description |
| owner_id | UUID | FK → users.user_id | Account owner |
| parent_account_id | UUID | FK → accounts.account_id | Parent account |
| status | VARCHAR(20) | DEFAULT 'Active' | Account status |
| created_at | TIMESTAMPTZ | DEFAULT now() | Record creation |
| updated_at | TIMESTAMPTZ | DEFAULT now() | Last update |
| created_by | UUID | FK → users.user_id | Created by user |
| modified_by | UUID | FK → users.user_id | Modified by user |

### contacts
Individual contacts associated with accounts.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| contact_id | UUID | PK, DEFAULT gen_random_uuid() | Unique contact identifier |
| first_name | VARCHAR(100) | NOT NULL | First name |
| last_name | VARCHAR(100) | NOT NULL | Last name |
| full_name | VARCHAR(200) | GENERATED | Full name |
| salutation | VARCHAR(20) | | Salutation (Mr., Ms., etc.) |
| title | VARCHAR(100) | | Job title |
| department | VARCHAR(100) | | Department |
| account_id | UUID | FK → accounts.account_id | Parent account |
| email | VARCHAR(255) | | Primary email (PII) |
| email_secondary | VARCHAR(255) | | Secondary email (PII) |
| phone_business | VARCHAR(50) | | Business phone (PII) |
| phone_mobile | VARCHAR(50) | | Mobile phone (PII) |
| phone_home | VARCHAR(50) | | Home phone (PII) |
| fax | VARCHAR(50) | | Fax number |
| mailing_street | VARCHAR(255) | | Mailing street |
| mailing_city | VARCHAR(100) | | Mailing city |
| mailing_state | VARCHAR(50) | | Mailing state |
| mailing_postal_code | VARCHAR(20) | | Mailing postal code |
| mailing_country | VARCHAR(100) | | Mailing country |
| birthdate | DATE | | Birth date |
| lead_source | VARCHAR(100) | | Lead source |
| do_not_call | BOOLEAN | DEFAULT false | Do not call flag |
| do_not_email | BOOLEAN | DEFAULT false | Do not email flag |
| description | TEXT | | Contact notes |
| owner_id | UUID | FK → users.user_id | Contact owner |
| reports_to_id | UUID | FK → contacts.contact_id | Reports to contact |
| status | VARCHAR(20) | DEFAULT 'Active' | Contact status |
| created_at | TIMESTAMPTZ | DEFAULT now() | Record creation |
| updated_at | TIMESTAMPTZ | DEFAULT now() | Last update |

### leads
Unqualified leads before conversion to accounts/contacts/opportunities.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| lead_id | UUID | PK, DEFAULT gen_random_uuid() | Unique lead identifier |
| first_name | VARCHAR(100) | | First name |
| last_name | VARCHAR(100) | NOT NULL | Last name |
| company_name | VARCHAR(255) | | Company name |
| title | VARCHAR(100) | | Job title |
| email | VARCHAR(255) | | Email (PII) |
| phone | VARCHAR(50) | | Phone (PII) |
| mobile | VARCHAR(50) | | Mobile (PII) |
| website | VARCHAR(255) | | Website |
| street | VARCHAR(255) | | Street address |
| city | VARCHAR(100) | | City |
| state | VARCHAR(50) | | State |
| postal_code | VARCHAR(20) | | Postal code |
| country | VARCHAR(100) | | Country |
| lead_source | VARCHAR(100) | | Lead source |
| lead_status | VARCHAR(50) | DEFAULT 'New' | Lead status |
| lead_rating | VARCHAR(20) | | Lead rating |
| industry | VARCHAR(100) | | Industry |
| annual_revenue | NUMERIC(15,2) | | Annual revenue |
| employee_count | INTEGER | | Employee count |
| description | TEXT | | Lead description |
| owner_id | UUID | FK → users.user_id | Lead owner |
| is_converted | BOOLEAN | DEFAULT false | Conversion flag |
| converted_account_id | UUID | FK → accounts.account_id | Converted account |
| converted_contact_id | UUID | FK → contacts.contact_id | Converted contact |
| converted_opportunity_id | UUID | FK → opportunities.opportunity_id | Converted opportunity |
| converted_date | TIMESTAMPTZ | | Conversion date |
| created_at | TIMESTAMPTZ | DEFAULT now() | Record creation |
| updated_at | TIMESTAMPTZ | DEFAULT now() | Last update |

### opportunities
Sales opportunities in the pipeline.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| opportunity_id | UUID | PK, DEFAULT gen_random_uuid() | Unique opportunity identifier |
| opportunity_name | VARCHAR(255) | NOT NULL | Opportunity name |
| account_id | UUID | FK → accounts.account_id | Associated account |
| primary_contact_id | UUID | FK → contacts.contact_id | Primary contact |
| amount | NUMERIC(15,2) | | Deal amount |
| probability | INTEGER | CHECK (0-100) | Win probability |
| expected_revenue | NUMERIC(15,2) | GENERATED | Expected revenue (amount * probability) |
| stage | VARCHAR(50) | NOT NULL | Pipeline stage |
| type | VARCHAR(50) | | Opportunity type |
| lead_source | VARCHAR(100) | | Lead source |
| close_date | DATE | | Expected close date |
| next_step | VARCHAR(255) | | Next step |
| description | TEXT | | Opportunity description |
| owner_id | UUID | FK → users.user_id | Opportunity owner |
| campaign_id | UUID | FK → campaigns.campaign_id | Source campaign |
| is_closed | BOOLEAN | DEFAULT false | Closed flag |
| is_won | BOOLEAN | DEFAULT false | Won flag |
| closed_reason | VARCHAR(255) | | Close reason |
| competitor_id | UUID | FK → accounts.account_id | Competitor account |
| created_at | TIMESTAMPTZ | DEFAULT now() | Record creation |
| updated_at | TIMESTAMPTZ | DEFAULT now() | Last update |

### activities
All activities including tasks, calls, meetings, and emails.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| activity_id | UUID | PK, DEFAULT gen_random_uuid() | Unique activity identifier |
| activity_type | VARCHAR(50) | NOT NULL | Activity type |
| subject | VARCHAR(255) | NOT NULL | Activity subject |
| description | TEXT | | Activity description |
| status | VARCHAR(50) | DEFAULT 'Open' | Activity status |
| priority | VARCHAR(20) | DEFAULT 'Normal' | Priority level |
| due_date | TIMESTAMPTZ | | Due date |
| start_date | TIMESTAMPTZ | | Start date |
| end_date | TIMESTAMPTZ | | End date |
| duration_minutes | INTEGER | | Duration in minutes |
| related_to_type | VARCHAR(50) | | Related entity type |
| related_to_id | UUID | | Related entity ID |
| owner_id | UUID | FK → users.user_id | Activity owner |
| assigned_to_id | UUID | FK → users.user_id | Assigned user |
| call_direction | VARCHAR(20) | | Call direction (Inbound/Outbound) |
| call_result | VARCHAR(50) | | Call result |
| location | VARCHAR(255) | | Meeting location |
| is_all_day | BOOLEAN | DEFAULT false | All-day event flag |
| email_to | TEXT | | Email recipients |
| email_cc | TEXT | | Email CC |
| email_bcc | TEXT | | Email BCC |
| email_body | TEXT | | Email body |
| completed_date | TIMESTAMPTZ | | Completion date |
| created_at | TIMESTAMPTZ | DEFAULT now() | Record creation |
| updated_at | TIMESTAMPTZ | DEFAULT now() | Last update |

### touchpoints
Sales touchpoints tracking meetings and interactions with prospects and customers.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| touchpoint_id | UUID | PK, DEFAULT gen_random_uuid() | Unique touchpoint identifier |
| touchpoint_type | VARCHAR(50) | NOT NULL | Touchpoint type |
| subject | VARCHAR(255) | NOT NULL | Subject |
| description | TEXT | | Description |
| touchpoint_date | TIMESTAMPTZ | NOT NULL | Touchpoint date |
| duration_minutes | INTEGER | | Duration in minutes |
| location | VARCHAR(255) | | Location |
| is_virtual | BOOLEAN | DEFAULT false | Virtual meeting flag |
| meeting_platform | VARCHAR(50) | | Meeting platform |
| lead_id | UUID | FK → leads.lead_id | Related lead |
| opportunity_id | UUID | FK → opportunities.opportunity_id | Related opportunity |
| account_id | UUID | FK → accounts.account_id | Related account |
| contact_id | UUID | FK → contacts.contact_id | Related contact |
| owner_id | UUID | FK → users.user_id | Owner |
| outcome | VARCHAR(100) | | Outcome |
| next_steps | TEXT | | Next steps |
| follow_up_date | DATE | | Follow-up date |
| engagement_score | INTEGER | CHECK (1-10) | Engagement score |
| internal_attendees | JSONB | | Internal attendees |
| external_attendees | JSONB | | External attendees |
| created_at | TIMESTAMPTZ | DEFAULT now() | Record creation |
| updated_at | TIMESTAMPTZ | DEFAULT now() | Last update |
| created_by | UUID | FK → users.user_id | Created by user |

---

## Sales & Marketing Entities

### campaigns
Marketing campaigns for lead generation and nurturing.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| campaign_id | UUID | PK | Unique campaign identifier |
| campaign_name | VARCHAR(255) | NOT NULL | Campaign name |
| type | VARCHAR(50) | | Campaign type |
| status | VARCHAR(50) | DEFAULT 'Planned' | Campaign status |
| start_date | DATE | | Start date |
| end_date | DATE | | End date |
| budgeted_cost | NUMERIC(15,2) | | Budgeted cost |
| actual_cost | NUMERIC(15,2) | | Actual cost |
| expected_revenue | NUMERIC(15,2) | | Expected revenue |
| expected_response | NUMERIC(5,2) | | Expected response rate |
| num_sent | INTEGER | DEFAULT 0 | Number sent |
| num_responses | INTEGER | DEFAULT 0 | Number of responses |
| parent_campaign_id | UUID | FK → campaigns.campaign_id | Parent campaign |
| description | TEXT | | Description |
| owner_id | UUID | FK → users.user_id | Campaign owner |
| created_at | TIMESTAMPTZ | DEFAULT now() | Record creation |
| updated_at | TIMESTAMPTZ | DEFAULT now() | Last update |

### products
Products and services available for sale.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| product_id | UUID | PK | Unique product identifier |
| product_name | VARCHAR(255) | NOT NULL | Product name |
| product_code | VARCHAR(50) | UNIQUE | Product code |
| description | TEXT | | Description |
| category | VARCHAR(100) | | Category |
| family | VARCHAR(100) | | Product family |
| unit_price | NUMERIC(15,2) | NOT NULL | Unit price |
| cost | NUMERIC(15,2) | | Cost |
| quantity_on_hand | INTEGER | DEFAULT 0 | Quantity in stock |
| is_active | BOOLEAN | DEFAULT true | Active flag |
| created_at | TIMESTAMPTZ | DEFAULT now() | Record creation |
| updated_at | TIMESTAMPTZ | DEFAULT now() | Last update |

### quotes
Sales quotes associated with opportunities.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| quote_id | UUID | PK | Unique quote identifier |
| quote_number | VARCHAR(50) | NOT NULL, UNIQUE | Quote number |
| quote_name | VARCHAR(255) | NOT NULL | Quote name |
| opportunity_id | UUID | FK → opportunities.opportunity_id | Related opportunity |
| account_id | UUID | FK → accounts.account_id | Related account |
| contact_id | UUID | FK → contacts.contact_id | Related contact |
| status | VARCHAR(50) | DEFAULT 'Draft' | Quote status |
| expiration_date | DATE | | Expiration date |
| subtotal | NUMERIC(15,2) | | Subtotal (computed from line items) |
| discount | NUMERIC(15,2) | DEFAULT 0 | Discount |
| tax | NUMERIC(15,2) | DEFAULT 0 | Tax |
| shipping | NUMERIC(15,2) | DEFAULT 0 | Shipping |
| total | NUMERIC(15,2) | | Total |
| description | TEXT | | Description |
| billing_street | VARCHAR(255) | | Billing address street |
| billing_city | VARCHAR(100) | | Billing city |
| billing_state | VARCHAR(50) | | Billing state |
| billing_postal_code | VARCHAR(20) | | Billing postal code |
| billing_country | VARCHAR(100) | | Billing country |
| owner_id | UUID | FK → users.user_id | Quote owner |
| created_at | TIMESTAMPTZ | DEFAULT now() | Record creation |
| updated_at | TIMESTAMPTZ | DEFAULT now() | Last update |

### quote_line_items
Line items linking products to quotes with quantity and pricing.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| line_item_id | UUID | PK, DEFAULT gen_random_uuid() | Unique line item identifier |
| quote_id | UUID | FK → quotes.quote_id ON DELETE CASCADE | Parent quote |
| product_id | UUID | FK → products.product_id | Referenced product |
| line_number | INTEGER | | Line item sort order |
| quantity | INTEGER | NOT NULL, DEFAULT 1 | Quantity |
| unit_price | NUMERIC(15,2) | NOT NULL | Unit price at time of quote |
| discount_percent | NUMERIC(5,2) | DEFAULT 0 | Line item discount percentage |
| total_price | NUMERIC(15,2) | | Computed total (quantity × unit_price × (1 - discount_percent/100)) |
| description | TEXT | | Line item description/notes |
| created_at | TIMESTAMPTZ | DEFAULT now() | Record creation |

### teams
Sales teams for territory and account management.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| team_id | UUID | PK, DEFAULT gen_random_uuid() | Unique team identifier |
| team_name | VARCHAR(255) | NOT NULL | Team name |
| description | TEXT | | Team description |
| manager_id | UUID | FK → users.user_id | Team manager |
| is_active | BOOLEAN | DEFAULT true | Active flag |
| created_at | TIMESTAMPTZ | DEFAULT now() | Record creation |

### price_books
Pricing tiers for different customer segments.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| price_book_id | UUID | PK, DEFAULT gen_random_uuid() | Unique price book identifier |
| name | VARCHAR(255) | NOT NULL | Price book name |
| description | TEXT | | Description |
| is_standard | BOOLEAN | DEFAULT false | Standard price book flag |
| is_active | BOOLEAN | DEFAULT true | Active flag |
| created_at | TIMESTAMPTZ | DEFAULT now() | Record creation |

### price_book_entries
Product pricing within specific price books.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| entry_id | UUID | PK, DEFAULT gen_random_uuid() | Unique entry identifier |
| price_book_id | UUID | FK → price_books.price_book_id ON DELETE CASCADE | Price book |
| product_id | UUID | FK → products.product_id ON DELETE CASCADE | Product |
| unit_price | NUMERIC(15,2) | NOT NULL | Unit price in this price book |
| use_standard_price | BOOLEAN | DEFAULT false | Use standard price flag |
| is_active | BOOLEAN | DEFAULT true | Active flag |

### notes
Notes attached to accounts, contacts, leads, opportunities, and cases.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| note_id | UUID | PK, DEFAULT gen_random_uuid() | Unique note identifier |
| title | VARCHAR(255) | | Note title |
| body | TEXT | | Note content |
| parent_type | VARCHAR(50) | | Parent entity type |
| parent_id | UUID | | Parent entity ID |
| owner_id | UUID | FK → users.user_id | Note owner |
| is_private | BOOLEAN | DEFAULT false | Private note flag |
| created_at | TIMESTAMPTZ | DEFAULT now() | Record creation |
| updated_at | TIMESTAMPTZ | DEFAULT now() | Last update |

### attachments
File attachments for various CRM entities.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| attachment_id | UUID | PK, DEFAULT gen_random_uuid() | Unique attachment identifier |
| file_name | VARCHAR(255) | NOT NULL | File name |
| file_size | BIGINT | | File size in bytes |
| content_type | VARCHAR(100) | | MIME type |
| file_path | VARCHAR(500) | | Storage path |
| parent_type | VARCHAR(50) | | Parent entity type |
| parent_id | UUID | | Parent entity ID |
| owner_id | UUID | FK → users.user_id | Attachment owner |
| created_at | TIMESTAMPTZ | DEFAULT now() | Record creation |

---

## Support Entities

### cases
Customer support cases and tickets.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| case_id | UUID | PK | Unique case identifier |
| case_number | VARCHAR(50) | NOT NULL, UNIQUE | Case number |
| subject | VARCHAR(255) | NOT NULL | Case subject |
| description | TEXT | | Case description |
| status | VARCHAR(50) | DEFAULT 'New' | Case status |
| priority | VARCHAR(20) | DEFAULT 'Medium' | Priority level |
| type | VARCHAR(50) | | Case type |
| origin | VARCHAR(50) | | Case origin |
| account_id | UUID | FK → accounts.account_id | Related account |
| contact_id | UUID | FK → contacts.contact_id | Related contact |
| owner_id | UUID | FK → users.user_id | Case owner |
| resolution | TEXT | | Resolution |
| closed_date | TIMESTAMPTZ | | Closed date |
| sla_due_date | TIMESTAMPTZ | | SLA due date |
| parent_case_id | UUID | FK → cases.case_id | Parent case |
| created_at | TIMESTAMPTZ | DEFAULT now() | Record creation |
| updated_at | TIMESTAMPTZ | DEFAULT now() | Last update |

---

## Junction Tables

### opportunity_contact_roles
Linking contacts to opportunities with their roles.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | UUID | PK | Unique identifier |
| opportunity_id | UUID | FK → opportunities.opportunity_id | Opportunity |
| contact_id | UUID | FK → contacts.contact_id | Contact |
| role | VARCHAR(50) | | Contact role |
| is_primary | BOOLEAN | DEFAULT false | Primary contact flag |

### team_members
Team membership junction table.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | UUID | PK | Unique identifier |
| team_id | UUID | FK → teams.team_id | Team |
| user_id | UUID | FK → users.user_id | User |
| role | VARCHAR(50) | | Role in team |

### activity_participants
Participants in activities, especially meetings.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | UUID | PK | Unique identifier |
| activity_id | UUID | FK → activities.activity_id | Activity |
| participant_type | VARCHAR(50) | | Participant type |
| participant_id | UUID | | Participant ID |
| response_status | VARCHAR(20) | | Response status |

### campaign_members
Leads and contacts associated with marketing campaigns.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| member_id | UUID | PK | Unique identifier |
| campaign_id | UUID | FK → campaigns.campaign_id ON DELETE CASCADE | Campaign |
| member_type | VARCHAR(50) | | Member type (Lead/Contact) |
| member_id_ref | UUID | | Member ID |
| status | VARCHAR(50) | | Member status |
| first_responded_date | TIMESTAMPTZ | | First response date |
| created_at | TIMESTAMPTZ | DEFAULT now() | Record creation |

### quote_line_items
*(See Sales & Marketing Entities section for full schema)*

Junction table linking quotes to products.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| line_item_id | UUID | PK | Unique identifier |
| quote_id | UUID | FK → quotes.quote_id | Quote |
| product_id | UUID | FK → products.product_id | Product |

---

## Entity Relationships

```
users ←──────────────────────────────────────────────┐
  │                                                   │
  ├── accounts (owner_id, created_by, modified_by)   │
  ├── contacts (owner_id)                            │
  ├── leads (owner_id)                               │
  ├── opportunities (owner_id)                       │
  ├── activities (owner_id, assigned_to_id)          │
  ├── touchpoints (owner_id, created_by)             │
  ├── campaigns (owner_id)                           │
  ├── cases (owner_id)                               │
  ├── quotes (owner_id)                              │
  └── teams (manager_id)                             │
                                                      │
accounts ←────────────────────────────────────────────┤
  │                                                   │
  ├── contacts (account_id)                          │
  ├── opportunities (account_id, competitor_id)      │
  ├── cases (account_id)                             │
  ├── quotes (account_id)                            │
  ├── touchpoints (account_id)                       │
  └── accounts (parent_account_id) [self-ref]        │
                                                      │
contacts ←────────────────────────────────────────────┤
  │                                                   │
  ├── opportunities (primary_contact_id)             │
  ├── cases (contact_id)                             │
  ├── quotes (contact_id)                            │
  ├── touchpoints (contact_id)                       │
  ├── opportunity_contact_roles (contact_id)         │
  └── contacts (reports_to_id) [self-ref]            │
                                                      │
leads ←───────────────────────────────────────────────┤
  │                                                   │
  └── touchpoints (lead_id)                          │
                                                      │
opportunities ←───────────────────────────────────────┤
  │                                                   │
  ├── quotes (opportunity_id)                        │
  ├── touchpoints (opportunity_id)                   │
  ├── opportunity_contact_roles (opportunity_id)     │
  └── leads (converted_opportunity_id)               │
                                                      │quotes ←──────────────────────────────────────────────┤
  │                                                   │
  └── quote_line_items (quote_id)                    │
                                                      │
products ←────────────────────────────────────────────┤
  │                                                   │
  └── quote_line_items (product_id)                  │
                                                      │campaigns ←───────────────────────────────────────────┤
  │                                                   │
  ├── opportunities (campaign_id)                    │
  ├── campaign_members (campaign_id)                 │
  └── campaigns (parent_campaign_id) [self-ref]      │
```

---

## Status Enums

### Account Status
- `Active`
- `Inactive`

### Contact Status
- `Active`
- `Inactive`

### Lead Status
- `New`
- `Contacted`
- `Qualified`
- `Unqualified`
- `Converted`

### Opportunity Stage
- `Prospecting`
- `Qualification`
- `Needs Analysis`
- `Value Proposition`
- `Proposal`
- `Negotiation`
- `Closed Won`
- `Closed Lost`

### Activity Status
- `Open`
- `In Progress`
- `Completed`
- `Cancelled`

### Activity Priority
- `Low`
- `Normal`
- `High`

### Case Status
- `New`
- `Working`
- `Escalated`
- `Closed`

### Case Priority
- `Low`
- `Medium`
- `High`
- `Critical`

### Quote Status
- `Draft`
- `Pending`
- `Accepted`
- `Rejected`
- `Expired`

### Campaign Status
- `Planned`
- `Active`
- `Completed`
- `Aborted`
