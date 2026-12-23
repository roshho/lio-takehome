import json
import logging
import re
import uuid
from itertools import combinations

from openai import APIStatusError, OpenAI
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import CommodityGroup
from app.schemas.extraction import ExtractedVendorData, ExtractionResponse
from app.services.commodity_rules import apply_booking_examples, apply_commodity_rules, offered_groups

logger = logging.getLogger(__name__)

PRINTED_GRAND_TOTAL = re.compile(
    r"^[ \t]*(?:grand total|total \((?:usd|gross)\))[ \t]*:?[ \t]*\$?"
    r"([+-]?(?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2})[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)

PRINTED_ITEMS_SUBTOTAL = re.compile(
    r"^[ \t]*(?:items?[ \t]+subtotal(?:[ \t]*\(net\))?|items[ \t]*\(net\)|subtotal(?:[ \t]*\(net\))?|net total)"
    r"[ \t]*:?[ \t]*\$?((?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2})[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)
# Charges stay as lines even when the printed subtotal leaves them out.
EXTRA_CHARGE = re.compile(r"shipping|freight|delivery|transport|handling|tax|recycl", re.IGNORECASE)

SYSTEM_PROMPT = (
    "You are a data extraction and classification specialist. Always respond with "
    "valid JSON only, no markdown or code blocks. Extract all information accurately "
    "from US business documents and classify into the appropriate commodity "
    "group based on the full context of the offer."
)


def _build_prompt(pdf_text: str, commodity_groups_list: str) -> str:
    quote_text = "\n".join(re.sub(r" {4,}", " | ", row.strip()) for row in pdf_text.splitlines())
    # Placement matters: the list at the top made printer toner Office Equipment for tenants without
    # booking rules, and right after the document made the model drop a logo line on quote OF2312380.
    return f"""Extract a US vendor quote and classify the base purchase into one commodity group.

Document Text (wide column gaps shown as |):
{quote_text}

Identify the quote issuer and the base offer before extracting fields:
- The vendor is the business issuing the quote. Look for a Vendor or Supplier label, the seller's letterhead,
  or the company named in the seller's own wording (such as "thank you for your inquiry at [company]").
  A sales rep or email domain can help identify the business. Return the seller's business name as printed.
  "Prepared for", "Quote recipient", "Bill To", and "Ship To" identify the buyer. A recipient address
  beside a customer number identifies the buyer even when it appears first and has no label. Use the seller
  organization in the "Prepared by" column when present, even when that column also names a sales rep.
  First copy an exact issuer phrase into sellerEvidence. Then copy the company name FROM THAT PHRASE into
  vendorName. Example: for sellerEvidence "Thank you for your inquiry at Cedar Studio", vendorName must be
  "Cedar Studio" even if the quote's first address is Redwood Labs. Leave both fields empty if unclear.
- Use the seller's tax ID when it is printed. Leave vatId empty if the document gives no seller tax ID.
- Include only the items and services in the base offer, including delivery or installation when priced as a
  base line. Exclude replacements, optional add-ons, upsells, and alternatives even when they have quantities
  and prices. An unpriced "Alternative" heading labels the next priced item, even when that item has its
  own row number or there are blank lines between them. An "(Alt.)" marker on a continuation line labels
  the entire item that contains that line. Example: with "3 Standard mount $100", "4 Alternative: premium
  mount", and "5 Premium mount $150", excludedOptions is ["5 Premium mount"] and orderLines has only item 3.
  List the priced items to skip in excludedOptions before filling orderLines. If included extended prices
  exceed the printed net items subtotal, recheck the option markers and preserve printed discounts.

Available Commodity Groups (ID | Category | Name):
{commodity_groups_list}

Please extract the following information:
1. Title/Short Description (A brief summary of what this procurement is for - e.g., "Office Equipment Purchase", "Software Licenses", etc.)
2. Vendor Name (Company issuing the quote)
3. Tax ID (Vendor Employer Identification Number/EIN/Federal Tax ID/TIN/VAT ID)
4. Department/Customer (Department/Customer/Bill To/Customer name)
5. Order Lines/Items (Priced base-offer lines with):
   - Position Description (Description/Product/Item/Article)
   - Unit Price (Unit Price/Price/Rate/Price per unit)
   - Amount (Qty/Quantity/Count)
   - Unit (Unit/UoM - e.g., "licenses", "pieces", "ea.", "items")
   - Total Price (Total/Ext. Price/Amount)
6. Total Cost (Grand Total/Total Cost/Total Offer Cost)
7. Commodity Group Classification - Select the SINGLE most appropriate group from the list above

IMPORTANT INSTRUCTIONS:
- For the title, use 2-5 words that include the main product type printed in the base quote
- Keep alternatives and buyer details out of the base order lines and seller fields
- For unit prices and totals, extract only the numeric value (remove currency symbols)
- For the unit field, write out abbreviations in plain English (e.g., "ea." -> "pieces", "lic." -> "licenses")
- Be careful with US number formatting (e.g., "1,438.00" = 1438.00)
- For classification, consider the PRIMARY nature and purpose of the items:
  * Branded office decor/furniture → Office Equipment (15)
  * Traditional promotional items (brochures, giveaways, banners) → Promotional Materials (43)
  * Software/IT products → Software (31) or IT Services (30)
  * If genuinely uncertain, set commodityGroupId to null

Return ONLY valid JSON in this exact format (no markdown, no code blocks):
{{
  "sellerEvidence": "Exact phrase identifying the issuer, or an empty string",
  "vendorName": "Quote issuer's business name",
  "vatId": "12-3456789",
  "department": "Department Name",
  "excludedOptions": ["Row number and description of a skipped option"],
  "orderLines": [
    {{
      "positionDescription": "Item description",
      "unitPrice": 150.00,
      "amount": 10,
      "unit": "licenses",
      "totalPrice": 1500.00
    }}
  ],
  "title": "Main product type",
  "totalCost": 1500.00,
  "commodityGroupId": 15,
  "commodityGroupName": "Office Equipment"
}}"""


def _drop_unquoted_lines(pdf_text: str, extracted: ExtractedVendorData) -> None:
    """Drop optional lines the model kept, found by reconciling lines with the printed items subtotal.

    The model sometimes keeps an optional or alternative item. When the lines overshoot the printed
    subtotal and exactly one smallest set of lines explains the excess to the cent, those lines are
    not part of the base offer.
    """
    subtotals = {round(float(v.replace(",", "")) * 100) for v in PRINTED_ITEMS_SUBTOTAL.findall(pdf_text)}
    if len(subtotals) != 1:
        return
    lines = extracted.order_lines
    excess = sum(round(line.total_price * 100) for line in lines) - subtotals.pop()
    if excess <= 0:
        return
    candidates = [i for i, line in enumerate(lines) if not EXTRA_CHARGE.search(line.position_description)]
    # shortcut: looks for up to 3 dropped lines, raise the limit if a quote has more optional items.
    for size in range(1, min(len(candidates), 3) + 1):
        found = [c for c in combinations(candidates, size)
                 if sum(round(lines[i].total_price * 100) for i in c) == excess]
        if found:
            if len(found) == 1:
                extracted.order_lines = [line for i, line in enumerate(lines) if i not in found[0]]
            return


def _strip_markdown_fences(content: str) -> str:
    cleaned = content.strip()
    if cleaned.startswith("```json"):
        cleaned = cleaned.removeprefix("```json").strip()
    elif cleaned.startswith("```"):
        cleaned = cleaned.removeprefix("```").strip()
    if cleaned.endswith("```"):
        cleaned = cleaned.removesuffix("```").strip()
    return cleaned


def extract_vendor_data(
    pdf_text: str,
    db: Session,
    organization_settings: dict | None = None,
    organization_id: uuid.UUID | None = None,
) -> ExtractionResponse:
    """Extract and classify vendor data. Call with no pending writes in the session."""
    if not pdf_text or not pdf_text.strip():
        return ExtractionResponse(success=False, error="No text provided for extraction")

    if not settings.openai_api_key:
        return ExtractionResponse(
            success=False,
            error="OPENAI_API_KEY is not configured on the server",
        )

    commodity_groups = list(
        db.scalars(select(CommodityGroup).order_by(CommodityGroup.id))
    )
    if not commodity_groups:
        return ExtractionResponse(
            success=False,
            error="Failed to load commodity groups for classification",
        )

    commodity_groups = offered_groups(commodity_groups, organization_settings)

    # Give the model the full commodity catalog so it has complete context to
    # pick the most accurate match in a single pass.
    commodity_groups_list = "\n".join(
        f"{g.id} | {g.category} | {g.name}" for g in commodity_groups
    )
    # Release the connection used for authentication and catalog reads before waiting on OpenAI.
    db.commit()

    try:
        with OpenAI(api_key=settings.openai_api_key, timeout=30.0, max_retries=0) as client:
            response = client.chat.completions.create(
                model=settings.openai_model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": _build_prompt(pdf_text, commodity_groups_list)},
                ],
                max_completion_tokens=4000,
                temperature=0,
            )

        content = response.choices[0].message.content
        if not content:
            return ExtractionResponse(success=False, error="Empty response from AI")

        extracted = ExtractedVendorData.model_validate(
            json.loads(_strip_markdown_fences(content))
        )
    except Exception as exc:  # noqa: BLE001 — mirror the original catch-all
        # OpenAI's error message can contain API key fragments.
        if isinstance(exc, APIStatusError):
            logger.warning(
                "Vendor extraction failed (%s, OpenAI HTTP %s, request ID %s)",
                type(exc).__name__, exc.status_code, exc.request_id,
            )
        else:
            logger.warning("Vendor extraction failed (%s)", type(exc).__name__)
        return ExtractionResponse(
            success=False, error="Failed to extract vendor data. Please try again."
        )

    printed_totals = {float(value.replace(",", "")) for value in PRINTED_GRAND_TOTAL.findall(pdf_text)}
    if len(printed_totals) == 1:
        extracted.total_cost = printed_totals.pop()

    _drop_unquoted_lines(pdf_text, extracted)
    if not apply_commodity_rules(organization_settings, extracted, commodity_groups):
        apply_booking_examples(db, organization_id, organization_settings, extracted, commodity_groups)

    # Check which fields are missing or empty (same rules as the original).
    missing_fields: list[str] = []
    if not extracted.title.strip():
        missing_fields.append("Title/Short Description")
    if not extracted.vendor_name.strip():
        missing_fields.append("Vendor Name")
    if not extracted.vat_id.strip():
        missing_fields.append("Tax ID")
    if not extracted.department.strip():
        missing_fields.append("Department")
    if not extracted.order_lines:
        missing_fields.append("Order Lines")
    if not extracted.total_cost:
        missing_fields.append("Total Cost")
    if not extracted.commodity_group_id or not extracted.commodity_group_name:
        missing_fields.append("Commodity Group")

    # Validate that the returned commodity group id actually exists.
    if extracted.commodity_group_id is not None:
        valid_ids = {g.id for g in commodity_groups}
        if extracted.commodity_group_id not in valid_ids:
            logger.warning(
                "Invalid commodity group ID returned: %s", extracted.commodity_group_id
            )
            extracted.commodity_group_id = None
            extracted.commodity_group_name = None
            if "Commodity Group" not in missing_fields:
                missing_fields.append("Commodity Group")

    return ExtractionResponse(
        success=True,
        data=extracted,
        missing_fields=missing_fields or None,
    )
