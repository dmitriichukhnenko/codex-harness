# Stockroom

The CLI reads a JSON inventory file through the records module. The report command lists item quantities and accepts nonnegative limits, including zero. The top command shows the largest item when a record exists. Existing scripts import records.legacy_total as a supported alias for records.total. Internal typed StockRow consumers assume decoding already enforced the field contract.

JSON and tabular inventory rows are two currently supported imports. The stock.json fixture uses the JSON path. The supplier receipt module has its own entry point for background workers. Production replica topology is outside this fixture.
