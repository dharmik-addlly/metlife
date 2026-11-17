$ErrorActionPreference = 'Stop'
$reviewDir = $PSScriptRoot
$workbookPath = Join-Path (Split-Path $reviewDir -Parent) 'MetLife_Cross_Market_Lead_Generation_Management_Questionnaire_v2.0.xlsx'
$excel = $null
$book = $null
try {
    $excel = New-Object -ComObject Excel.Application
    $excel.Visible = $false
    $excel.DisplayAlerts = $false
    $excel.AutomationSecurity = 3
    $book = $excel.Workbooks.Open($workbookPath, 0, $true)
    $results = @()
    foreach ($sheet in $book.Worksheets) {
        $lastRow = $sheet.UsedRange.Rows.Count
        for ($row = 7; $row -le $lastRow; $row++) {
            $originalHeight = $sheet.Rows.Item($row).RowHeight
            $sheet.Rows.Item($row).AutoFit() | Out-Null
            $neededHeight = $sheet.Rows.Item($row).RowHeight
            $results += [PSCustomObject]@{
                Sheet = $sheet.Name
                Question = $sheet.Cells.Item($row, 1).Text
                ConfiguredHeight = $originalHeight
                ExcelAutoFitHeight = $neededHeight
                Fits = ($originalHeight -ge $neededHeight)
            }
            $sheet.Rows.Item($row).RowHeight = $originalHeight
        }
    }
    $results | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $reviewDir 'excel_layout_check.json') -Encoding UTF8
    $book.ExportAsFixedFormat(0, (Join-Path $reviewDir 'workbook_preview.pdf'))
    $failures = @($results | Where-Object { -not $_.Fits })
    Write-Output ('Checked {0} question rows in Excel; insufficient-height rows: {1}' -f $results.Count, $failures.Count)
    $failures | Format-Table -AutoSize
} finally {
    if ($null -ne $book) { $book.Close($false); [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($book) }
    if ($null -ne $excel) { $excel.Quit(); [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($excel) }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}
