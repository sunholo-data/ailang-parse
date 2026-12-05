# Markdown to an Excel workbook: one sheet per table,
# named from the heading directly above it
docparse suppliers.md --convert suppliers.xlsx

# The same file as an OpenDocument spreadsheet (LibreOffice, Numbers)
docparse suppliers.md --convert suppliers.ods

# Read the workbook back: every sheet, cell values, link targets
docparse suppliers.xlsx                              # writes suppliers.xlsx.json
docparse suppliers.xlsx --convert suppliers-back.md  # or back to Markdown
