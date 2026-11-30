$ErrorActionPreference = 'Stop'
$reviewDir = $PSScriptRoot
$folder = Split-Path $reviewDir -Parent
$files = @('MetLife_Cross_Market_Lead_Generation_Management_Questionnaire_v2.1.xlsx', 'MetLife_Bangladesh_Lead_Management_First_Wave_v2.1.xlsx')
$excel = $null
$book = $null
$results = @()
try {
    $excel = New-Object -ComObject Excel.Application
    $excel.Visible = $false
    $excel.DisplayAlerts = $false
    $excel.AutomationSecurity = 3
    foreach ($file in $files) {
        $book = $excel.Workbooks.Open((Join-Path $folder $file), 0, $true)
        foreach ($sheet in $book.Worksheets) {
            for ($row = 11; $row -le $sheet.UsedRange.Rows.Count; $row++) {
                $original = $sheet.Rows.Item($row).RowHeight
                $sheet.Rows.Item($row).AutoFit() | Out-Null
                $needed = $sheet.Rows.Item($row).RowHeight
                $results += [PSCustomObject]@{File=$file;Sheet=$sheet.Name;Row=$row;Question=$sheet.Cells.Item($row,1).Text;Height=$original;Needed=$needed;Fits=($original -ge $needed)}
                $sheet.Rows.Item($row).RowHeight = $original
            }
        }
        $book.Close($false)
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($book)
        $book = $null
    }
    $results | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $reviewDir 'excel_layout_check.json') -Encoding UTF8
    $failed = @($results | Where-Object { -not $_.Fits })
    Write-Output ('Checked {0} rows; insufficient-height rows: {1}' -f $results.Count, $failed.Count)
    $failed | Format-Table -AutoSize
} finally {
    if ($null -ne $book) { $book.Close($false); [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($book) }
    if ($null -ne $excel) { $excel.Quit(); [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($excel) }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}
