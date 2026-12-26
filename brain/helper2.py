"""The second fixed PowerShell script: Word, PowerPoint, facts about the PC, pictures, the Recycle Bin and Windows' own lists.
Like the Excel helper: started once, kept warm, and whatever you or an AI says only ever arrives as data (JSON), never as code."""

SCRIPT = r"""
$ErrorActionPreference='Stop'
try { [Console]::OutputEncoding=New-Object Text.UTF8Encoding($false) } catch {}
$HWND=0
function Get-App($n) {
  $a=$null; try { $a=[Runtime.InteropServices.Marshal]::GetActiveObject($n+'.Application') } catch {}
  if ($a) { $c= if ($n -eq 'Excel') { $a.Workbooks } elseif ($n -eq 'Word') { $a.Documents } else { $a.Presentations }
    if ($a.Visible -or $c.Count -gt 0) { if ($c.Count -gt 0 -or -not $script:HWND) { return $a } } }
  # an empty or hidden leftover answers for a program that has a real window with a document: ask that window
  if (-not $script:HWND) { if ($a) { try { $a.Visible=-1 } catch {}; return $a }; throw ($n+' is not open') }
  # a program that just started isn't on Windows' list yet: ask its window
  if (-not ('Om2' -as [type])) { Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; public static class Om2 { [DllImport("oleacc.dll")] static extern int AccessibleObjectFromWindow(IntPtr h, uint id, ref Guid g, [MarshalAs(UnmanagedType.IDispatch)] out object o); public static object Get(long h) { Guid g = new Guid("00020400-0000-0000-C000-000000000046"); object o; AccessibleObjectFromWindow(new IntPtr(h), 0xFFFFFFF0, ref g, out o); return o; } }' }
  $w=$null; try { $w=[Om2]::Get([long]$script:HWND) } catch {}; if ($w) { return $w.Application }; if ($a) { return $a }; throw ($n+' is not open')
}
function Rgb($h) { $h=([string]$h).TrimStart('#'); return [Convert]::ToInt32($h.Substring(0,2),16)+256*[Convert]::ToInt32($h.Substring(2,2),16)+65536*[Convert]::ToInt32($h.Substring(4,2),16) }
$STYLE=@{title=-63;subtitle=-75;h1=-2;h2=-3;h3=-4;text=-1;bullet=-49;number=-50;quote=-181}
function Set-Style($doc,$r,$k) { $n=$STYLE[[string]$k]; if ($n -eq $null) { $n=-1 }; try { $r.Style=[int]$n } catch { $s=$doc.Styles.Item([int]$n); $r.Style=$s } }
function Last-Line($doc) { $p=$doc.Paragraphs.Last.Range; if ($p.Text.Trim([char]13,[char]7,' ').Length -gt 0 -or $p.InlineShapes.Count -gt 0) { $doc.Content.InsertParagraphAfter(); $p=$doc.Paragraphs.Last.Range; Set-Style $doc $p 'text' }; return $p }
function Word-Range($app,$doc,$at) {
  $at=[string]$at
  if ($at -eq '' -or $at -eq 'all') { return ,@($doc.Content) }
  if ($at -eq 'selection') { return ,@($app.Selection.Range) }
  if ($at -eq 'first') { return ,@($doc.Paragraphs.First.Range) }
  if ($at -eq 'last') { return ,@($doc.Paragraphs.Last.Range) }
  if ($at -match '^\d+$') { return ,@($doc.Paragraphs.Item([int]$at).Range) }
  $hit=@()
  if ($at -eq 'headings' -or $at -eq 'body') { foreach($p in $doc.Paragraphs){ if (($p.OutlineLevel -lt 10) -eq ($at -eq 'headings')) { $hit+=$p.Range } } ; if (-not $hit) { throw ('there are no '+$at) }; return ,$hit }
  $r=$doc.Content; $r.Find.ClearFormatting()
  while ($r.Find.Execute($at) -and $hit.Count -lt 200) { $hit+=$r.Duplicate; $r.Collapse(0) }
  if (-not $hit) { throw ('the document does not say: '+$at) }
  return ,$hit
}
function Word-Work($q) {
  $out=@{ok=$true}; $app=Get-App 'Word'
  if ($app.Documents.Count -eq 0) { $app.Documents.Add() | Out-Null }
  $doc=$app.ActiveDocument; $out.name=[string]$doc.Name
  if ($q.do -eq 'w_new') { $doc=$app.Documents.Add(); $app.Activate(); $out.name=[string]$doc.Name; return $out }
  if ($q.do -eq 'w_probe') { $p=$doc.Paragraphs.Item([int]$q.n).Range; $out.text=[string]$p.Text; $out.bold=[int]$p.Font.Bold; $out.size=[double]$p.Font.Size; $out.color=[int]$p.Font.Color; $out.align=[int]$p.ParagraphFormat.Alignment; $out.spacing=[int]$p.ParagraphFormat.LineSpacingRule; $out.numbers=[int]$doc.Sections.Item(1).Footers.Item(1).PageNumbers.Count; $out.tables=[int]$doc.Tables.Count; $out.docs=[int]$app.Documents.Count; return $out }
  if ($q.do -eq 'w_close') { foreach($d in @($app.Documents)){ if ($d.Name -eq [string]$q.name -and -not $d.Path) { $d.Saved=$true; $d.Close(); return $out } }; throw 'not my document' }
  if ($q.do -eq 'w_undo') { $out.ok=[bool]$doc.Undo([int]$q.n); return $out }
  if ($q.do -eq 'w_count') { $out.words=$doc.ComputeStatistics(0); $out.pages=$doc.ComputeStatistics(2); return $out }
  if ($q.do -eq 'w_read') {
    $n=@(); $i=0; foreach($p in $doc.Paragraphs){ $i++; if ($i -gt 250) { break }; $t=([string]$p.Range.Text).Trim([char]13,[char]7,' '); if ($t) { if ($t.Length -gt 220) { $t=$t.Substring(0,220)+'...' }; $n+=([string]$i+'|'+$(if ($p.OutlineLevel -lt 10) {'h'+$p.OutlineLevel} else {'text'})+'|'+$t) } }
    $out.rows=$n; return $out
  }
  if ($q.do -eq 'w_spell') { $n=@(); foreach($e in $doc.SpellingErrors){ if ($n.Count -ge 12) { break }; $n+=[string]$e.Text }; $out.count=$doc.SpellingErrors.Count; $out.words=$n; return $out }
  if ($q.do -eq 'w_pdf') { $doc.ExportAsFixedFormat([string]$q.path,17); return $out }
  $before=[int]$doc.Characters.Count; $app.UndoRecord.StartCustomRecord('Featherfall')
  try {
    if ($q.do -eq 'w_write') {
      foreach($b in @($q.blocks)) { $p=Last-Line $doc; $p.InsertBefore([string]$b.t); $p=$doc.Paragraphs.Last.Range; Set-Style $doc $p $b.k }
      $doc.Paragraphs.Last.Range.Select(); $app.Selection.EndKey(6) | Out-Null
    }
    elseif ($q.do -eq 'w_replace') {
      $a=[string]$q.find; $b=[string]$q.with; $n=([regex]::Matches([string]$doc.Content.Text,[regex]::Escape($a),'IgnoreCase')).Count
      if ($n -eq 0) { throw ('the document does not say: '+$a) }
      $r=$doc.Content; $r.Find.ClearFormatting(); $r.Find.Replacement.ClearFormatting()
      $r.Find.Execute($a,$false,$false,$false,$false,$false,$true,0,$false,$b,2) | Out-Null; $out.n=$n
    }
    elseif ($q.do -eq 'w_format') {
      $rs=Word-Range $app $doc $q.at; $out.n=@($rs).Count
      foreach($r in $rs) {
        if ($q.style) { Set-Style $doc $r $q.style }
        if ($q.bold -ne $null) { $r.Font.Bold=[int][bool]$q.bold }; if ($q.italic -ne $null) { $r.Font.Italic=[int][bool]$q.italic }; if ($q.underline -ne $null) { $r.Font.Underline=[int][bool]$q.underline }
        if ($q.size) { $r.Font.Size=[single]$q.size }; if ($q.font) { $r.Font.Name=[string]$q.font }; if ($q.color) { $r.Font.Color=(Rgb $q.color) }
        if ($q.highlight -ne $null) { $r.HighlightColorIndex=$(if ($q.highlight) {7} else {0}) }
        if ($q.align) { $r.ParagraphFormat.Alignment=@{left=0;center=1;right=2;justify=3}[[string]$q.align] }
        if ($q.spacing) { $r.ParagraphFormat.LineSpacingRule=$(if ([double]$q.spacing -ge 2) {2} elseif ([double]$q.spacing -ge 1.5) {1} else {0}) }
      }
      $out.bold=[int]@($rs)[0].Font.Bold; $out.size=[double]@($rs)[0].Font.Size
    }
    elseif ($q.do -eq 'w_table') {
      $rows=@($q.rows); $w=(@($rows) | ForEach-Object { @($_.c).Count } | Measure-Object -Maximum).Maximum
      $t=$doc.Tables.Add((Last-Line $doc),$rows.Count,$w); $t.Borders.Enable=1; $i=0
      foreach($row in $rows){ $i++; $j=0; foreach($v in @($row.c)){ $j++; $t.Cell($i,$j).Range.Text=[string]$v } }
      $t.Rows.Item(1).Range.Font.Bold=1; $t.Rows.Item(1).Shading.BackgroundPatternColor=(Rgb '#dbe5f1'); $doc.Content.InsertParagraphAfter(); $out.n=$rows.Count
    }
    elseif ($q.do -eq 'w_picture') { $p=Last-Line $doc; $s=$doc.InlineShapes.AddPicture([string]$q.path,$false,$true,$p); if ($s.Width -gt 430) { $s.LockAspectRatio=-1; $s.Width=430 }; $doc.Content.InsertParagraphAfter() }
    elseif ($q.do -eq 'w_page') {
      if ($q.numbers) { $doc.Sections.Item(1).Footers.Item(1).PageNumbers.Add(1) | Out-Null }
      if ($q.header) { $doc.Sections.Item(1).Headers.Item(1).Range.Text=[string]$q.header }
      if ($q.landscape -ne $null) { $doc.PageSetup.Orientation=[int][bool]$q.landscape }
      if ($q.margins) { $m=[single]([double]$q.margins*28.35); $doc.PageSetup.LeftMargin=$m; $doc.PageSetup.RightMargin=$m; $doc.PageSetup.TopMargin=$m; $doc.PageSetup.BottomMargin=$m }
      if ($q.columns) { $doc.PageSetup.TextColumns.SetCount([int]$q.columns) }
      if ($q.newpage) { $r=$doc.Content; $r.Collapse(0); $r.InsertBreak(7) }
      if ($q.contents) { $r=$doc.Range(0,0); $r.InsertParagraphBefore(); $r=$doc.Range(0,0); $doc.TablesOfContents.Add($r,$true,1,3) | Out-Null }
    }
    else { throw 'unknown Word action' }
  } finally { $app.UndoRecord.EndCustomRecord() }
  $out.grew=[int]$doc.Characters.Count-$before; return $out
}
function Fill-Slide($s,$b) {
  if ($b.title -ne $null -and $s.Shapes.HasTitle) { $s.Shapes.Title.TextFrame.TextRange.Text=[string]$b.title }
  if ($b.points -ne $null) { $body=$null; foreach($x in $s.Shapes){ if ($x.HasTextFrame -and -not ($s.Shapes.HasTitle -and $x.Name -eq $s.Shapes.Title.Name)) { $body=$x; break } }
    if (-not $body) { $body=$s.Shapes.AddTextbox(1,50,130,620,340) }; $body.TextFrame.TextRange.Text=(@($b.points) -join "`r") }
  if ($b.notes) { $s.NotesPage.Shapes.Placeholders.Item(2).TextFrame.TextRange.Text=[string]$b.notes }
}
function Slides-Work($q) {
  $out=@{ok=$true}; $app=Get-App 'PowerPoint'
  if ($q.do -eq 'p_new' -or $app.Presentations.Count -eq 0) { $p=$app.Presentations.Add(); if ($q.do -eq 'p_new') { $out.name=[string]$p.Name; return $out } }
  $pres=$app.ActivePresentation; $out.name=[string]$pres.Name
  if ($q.do -eq 'p_close') { for($i=$app.Presentations.Count;$i -ge 1;$i--){ $d=$app.Presentations.Item($i); if ($d.Name -eq [string]$q.name -and -not [string]$d.Path) { try { $d.Saved=-1 } catch {}; $d.Close(); return $out } }; throw ('not my slides: '+$app.ActivePresentation.Name) }
  if ($q.do -eq 'p_step') { $v=$app.SlideShowWindows.Item(1).View; if ($q.way -eq 'end') { $v.Exit() } elseif ($q.way -eq 'back') { $v.Previous() } else { $v.Next() }; return $out }
  if ($q.do -eq 'p_read') { $n=@(); foreach($s in $pres.Slides){ $t=@(); foreach($x in $s.Shapes){ if ($x.HasTextFrame -and $x.TextFrame.HasText) { $t+=([string]$x.TextFrame.TextRange.Text -replace "[\r\n\v]+",' / ') } }; $n+=([string]$s.SlideIndex+'|'+($t -join ' || ')) }; $out.rows=$n; return $out }
  if ($q.do -eq 'p_pdf') { $pres.SaveCopyAs([string]$q.path,32); return $out }
  if ($q.do -eq 'p_undo') { $app.CommandBars.ExecuteMso('Undo'); return $out }
  if ($q.do -eq 'p_show') { $pres.SlideShowSettings.Run() | Out-Null; return $out }
  try { $app.StartNewUndoEntry() } catch {}
  if ($q.do -eq 'p_add' -and $pres.Slides.Count -eq 1) { $blank=$true; foreach($x in $pres.Slides.Item(1).Shapes){ if (-not $x.HasTextFrame -or $x.TextFrame.HasText) { $blank=$false } }; if ($blank) { $pres.Slides.Item(1).Delete() } }
  $count=$pres.Slides.Count; $n=[int]$q.n; if ($n -eq 0 -and $count) { try { $n=$app.ActiveWindow.View.Slide.SlideIndex } catch { $n=$count } }; if ($n -lt 0) { $n=$count }
  if ($q.do -eq 'p_add') {
    foreach($b in @($q.slides)) { $i=$pres.Slides.Count+1; $k= if ($i -eq 1 -and @($b.points).Count -le 1) {1} else {2}; $s=$pres.Slides.Add($i,$k); Fill-Slide $s $b }
    try { $app.ActiveWindow.View.GotoSlide($count+1) } catch {}; $out.count=$pres.Slides.Count; $out.added=$pres.Slides.Count-$count; return $out
  }
  if ($n -lt 1 -or $n -gt $count) { throw ('there is no slide '+$n+', only '+$count) }
  $s=$pres.Slides.Item($n); $out.n=$n; if ($s.Shapes.HasTitle) { $out.title=[string]$s.Shapes.Title.TextFrame.TextRange.Text }
  if ($q.do -eq 'p_set') { Fill-Slide $s $q }
  elseif ($q.do -eq 'p_delete') { $s.Delete(); $out.count=$pres.Slides.Count }
  elseif ($q.do -eq 'p_move') { $s.MoveTo([Math]::Max(1,[Math]::Min($count,[int]$q.to))) }
  elseif ($q.do -eq 'p_copy') { $s.Duplicate() | Out-Null; $out.count=$pres.Slides.Count }
  elseif ($q.do -eq 'p_goto') { $app.ActiveWindow.View.GotoSlide($n) }
  elseif ($q.do -eq 'p_picture') { $w=$pres.PageSetup.SlideWidth; $h=$pres.PageSetup.SlideHeight; $x=$s.Shapes.AddPicture([string]$q.path,0,-1,0,0); $x.LockAspectRatio=-1; $x.Height=$h*0.55; if ($x.Width -gt $w*0.45) { $x.Width=$w*0.45 }; $x.Left=$w-$x.Width-30; $x.Top=($h-$x.Height)/2+30 }
  elseif ($q.do -eq 'p_look') {
    if ($q.theme) { $dir=Join-Path (Split-Path $app.Path) 'Document Themes 16'; $f=Get-ChildItem -LiteralPath $dir -Filter *.thmx | Where-Object { $_.BaseName -like ('*'+[string]$q.theme+'*') } | Select-Object -First 1; if (-not $f) { throw ('no theme with that name. There are: '+((Get-ChildItem -LiteralPath $dir -Filter *.thmx | Select-Object -First 25 | ForEach-Object { $_.BaseName }) -join ', ')) }; $pres.ApplyTheme($f.FullName); $out.theme=$f.BaseName }
    if ($q.background) { foreach($m in @($pres.SlideMaster)) { $m.Background.Fill.Solid(); $m.Background.Fill.ForeColor.RGB=(Rgb $q.background) } }
    foreach($t in $pres.Slides) { foreach($x in $t.Shapes) { if ($x.HasTextFrame) { if ($q.color) { $x.TextFrame.TextRange.Font.Color.RGB=(Rgb $q.color) }; if ($q.font) { $x.TextFrame.TextRange.Font.Name=[string]$q.font } } }; if ($q.fade -ne $null) { $t.SlideShowTransition.EntryEffect=$(if ($q.fade) {1793} else {0}) } }
  }
  else { throw 'unknown PowerPoint action' }
  return $out
}
function Fact($n) {
  if ($n -eq 'windows_version') { $k=Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'; return ('Windows '+$(if ([int]$k.CurrentBuild -ge 22000) {'11'} else {'10'})+' '+$k.EditionID+', version '+$k.DisplayVersion+', build '+$k.CurrentBuild) }
  if ($n -eq 'pc_specs') { $c=(Get-CimInstance Win32_Processor | Select-Object -First 1).Name.Trim(); $m=[Math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory/1GB); $g=(Get-CimInstance Win32_VideoController | Where-Object { $_.Name -notmatch 'Basic|Remote|Virtual|IDD' } | ForEach-Object { $_.Name }) -join ' and '; return ($c+', '+$m+' GB memory, '+$g) }
  if ($n -eq 'network') { $p=@(Get-NetConnectionProfile -ErrorAction SilentlyContinue); if (-not $p) { return 'you are not connected to any network' }; return ('you are on '+(($p | ForEach-Object { $_.Name+' ('+$_.InterfaceAlias+$(if ([string]$_.IPv4Connectivity -eq 'Internet') {', internet works'} else {', no internet'})+')' }) -join ' and ')) }
  if ($n -eq 'uptime') { $t=(Get-Date)-(Get-CimInstance Win32_OperatingSystem).LastBootUpTime; return ('on for '+$(if ($t.Days) { [string]$t.Days+' days, ' } else { '' })+$t.Hours+' hours and '+$t.Minutes+' minutes') }
  if ($n -eq 'ip_address') { $i=Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway } | Select-Object -First 1; if (-not $i) { return 'this PC is not on a network' }; return ('this PC is '+$i.IPv4Address.IPAddress+' on '+$i.InterfaceAlias) }
  if ($n -eq 'printers') { $p=@(Get-CimInstance Win32_Printer); if (-not $p) { return 'there is no printer' }; return ((($p | ForEach-Object { $_.Name+$(if ($_.Default) {' (default)'} else {''}) }) -join ', ')) }
  if ($n -eq 'startup_apps') { $p=@(Get-CimInstance Win32_StartupCommand | ForEach-Object { $_.Name } | Sort-Object -Unique); if (-not $p) { return 'nothing starts by itself' }; return ([string]$p.Count+' start with Windows: '+(($p | Select-Object -First 14) -join ', ')) }
  if ($n -eq 'disks') { return ((Get-CimInstance Win32_LogicalDisk | Where-Object { $_.Size } | ForEach-Object { $_.DeviceID+' '+[Math]::Round($_.FreeSpace/1GB)+' GB free of '+[Math]::Round($_.Size/1GB)+$(if ($_.DriveType -eq 2) {' (USB)'} else {''}) }) -join ', ') }
  if ($n -eq 'screen_size') { return ((Get-CimInstance Win32_VideoController | Where-Object { $_.CurrentHorizontalResolution } | ForEach-Object { [string]$_.CurrentHorizontalResolution+' by '+$_.CurrentVerticalResolution+' at '+$_.CurrentRefreshRate+' Hz' }) -join ', ') }
  if ($n -eq 'installed_programs') { $p=@(foreach($r in 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*','HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*'){ Get-ItemProperty $r -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -and -not $_.SystemComponent } }); return ([string]$p.Count+' programs, newest: '+(($p | Where-Object { $_.InstallDate } | Sort-Object InstallDate -Descending | Select-Object -First 6 | ForEach-Object { $_.DisplayName }) -join ', ')) }
  if ($n -eq 'bluetooth_devices') { $p=@(Get-PnpDevice -Class Bluetooth -ErrorAction SilentlyContinue | Where-Object { $_.InstanceId -like 'BTH*\DEV_*' } | ForEach-Object { $_.FriendlyName } | Sort-Object -Unique); if (-not $p) { return 'no Bluetooth devices are paired' }; return ('paired: '+($p -join ', ')) }
  if ($n -eq 'battery_health') { $f=(Get-CimInstance -Namespace root/WMI -ClassName BatteryFullChargedCapacity | Select-Object -First 1).FullChargedCapacity; $d=(Get-CimInstance -Namespace root/WMI -ClassName BatteryStaticData | Select-Object -First 1).DesignedCapacity; return ('the battery still holds '+[Math]::Round(100*$f/$d)+'% of what it held when new') }
  throw 'I do not know that'
}
function Clean($s) { return ([string]$s -replace '[\r\n\t|]+',' ') }
function Work($q) {
  $out=@{ok=$true}; $do=[string]$q.do; $script:HWND=[long]$q.hwnd
  if ($do -eq 'ping') { return $out }
  if ($do.StartsWith('w_')) { return (Word-Work $q) }
  if ($do.StartsWith('p_')) { return (Slides-Work $q) }
  if ($do -eq 'fact') { $out.say=[string](Fact ([string]$q.name)); return $out }
  if ($do -eq 'x_probe') { $a=Get-App 'Excel'; $out.books=[int]$a.Workbooks.Count; if ($a.ActiveSheet) { $out.charts=[int]$a.ActiveSheet.ChartObjects().Count }; return $out }
  if ($do -eq 'close_unsaved') {
    $a=Get-App ([string]$q.app); $n=@()
    if ($q.app -eq 'Excel') { $c=$a.Workbooks; $now=$a.ActiveWorkbook } elseif ($q.app -eq 'Word') { $c=$a.Documents; $now=$a.ActiveDocument } else { $c=$a.Presentations; $now=$a.ActivePresentation }
    if ($c.Count -eq 0) { $a.Quit(); $out.names=''; return $out }
    if (-not $now) { throw 'nothing is open there' }
    for($i=$c.Count;$i -ge 1;$i--) { $d=$c.Item($i); if ($q.mine -and [string]$d.Path -and -not (@($q.mine) -contains [string]$d.Name)) { continue }; if ($q.all -or $d.Name -eq $now.Name) { $n+=[string]$d.Name; if ($q.app -eq 'PowerPoint') { try { $d.Saved=-1 } catch {}; $d.Close() } elseif ($q.app -eq 'Excel') { $d.Close($false) } else { $d.Saved=$true; $d.Close() } } }
    if ($q.app -eq 'Excel') { for($i=$c.Count;$i -ge 1;$i--) { $d=$c.Item($i); $empty=-not [string]$d.Path; if ($empty) { foreach($s in $d.Worksheets) { if ($s.UsedRange.Address($false,$false) -ne 'A1' -or $s.Range('A1').Formula) { $empty=$false } } }; if ($empty) { $d.Close($false) } } }   # the untouched sheet Excel started with
    if ($c.Count -eq 0) { $a.Quit() }; $out.names=($n -join ', '); return $out
  }
  if ($do -eq 'x_pdf') { (Get-App 'Excel').ActiveSheet.ExportAsFixedFormat(0,[string]$q.path); return $out }
  if ($do -eq 'shortcut') { $s=(New-Object -ComObject WScript.Shell).CreateShortcut([string]$q.at); $s.TargetPath=[string]$q.to; $s.Save(); return $out }
  if ($do -eq 'bin') {
    $hit=$null; foreach($i in (New-Object -ComObject Shell.Application).Namespace(10).Items()){ if (([string]$i.Name).ToLower().Contains(([string]$q.name).ToLower())) { if (-not $hit -or $i.ModifyDate -ge $hit.ModifyDate) { $hit=$i } } }
    if (-not $hit) { throw 'not in the bin' }
    $n=[IO.Path]::GetFileName([string]$hit.Name); $e=[IO.Path]::GetExtension([string]$hit.Path); if ($e -and -not $n.EndsWith($e)) { $n+=$e }
    $path=[IO.Path]::Combine([string]$hit.ExtendedProperty('System.Recycle.DeletedFrom'),$n); if (Test-Path -LiteralPath $path) { throw 'a file with that name is already there' }
    $hit.InvokeVerb('undelete'); for($n=0;$n -lt 30 -and -not (Test-Path -LiteralPath $path);$n++){ Start-Sleep -Milliseconds 100 }; $out.path=$path; return $out
  }
  if ($do -eq 'picture') {
    Add-Type -AssemblyName System.Drawing; $a=[Drawing.Image]::FromFile([string]$q.path)
    try {
      if ([int]$q.turn) { $a.RotateFlip([Drawing.RotateFlipType][int]$q.turn) }
      $w=$a.Width; $h=$a.Height; if ([int]$q.width) { $h=[Math]::Max(1,[int]($h*[int]$q.width/$w)); $w=[int]$q.width }
      $b=New-Object Drawing.Bitmap $w,$h; $g=[Drawing.Graphics]::FromImage($b); $g.InterpolationMode='HighQualityBicubic'; if ($q.kind -eq 'jpg') { $g.Clear([Drawing.Color]::White) }; $g.DrawImage($a,0,0,$w,$h); $g.Dispose()
      $f=@{jpg='Jpeg';png='Png';bmp='Bmp';gif='Gif'}[[string]$q.kind]; $b.Save([string]$q.out,[Drawing.Imaging.ImageFormat]::$f); $b.Dispose(); $out.w=$w; $out.h=$h
    } finally { $a.Dispose() }; return $out
  }
  if ($do -eq 'tasks') { $n=@(); foreach($i in (New-Object -ComObject Shell.Application).Namespace('shell:::{ED7BA470-8E54-465E-825C-99712043E01C}').Items()){ $k=''; try { $k=@($i.ExtendedProperty('System.Keywords')) -join ' ' } catch {}; $n+=((Clean $i.Name)+'|'+(Clean $k)) }; $out.rows=$n; return $out }
  if ($do -eq 'task') { foreach($i in (New-Object -ComObject Shell.Application).Namespace('shell:::{ED7BA470-8E54-465E-825C-99712043E01C}').Items()){ if ((Clean $i.Name) -eq [string]$q.name) { $i.InvokeVerb(); return $out } }; throw 'that page is gone' }
  if ($do -eq 'apps') { $n=@(); foreach($i in (New-Object -ComObject Shell.Application).Namespace('shell:AppsFolder').Items()){ $n+=((Clean $i.Name)+'|'+[string]$i.Path) }; $out.rows=$n; return $out }
  throw 'unknown'
}
function Answer($line) {
  try { $r=Work ($line | ConvertFrom-Json) } catch { $r=@{ok=$false;why=$_.Exception.Message;line=([string]$_.InvocationInfo.Line).Trim()} }
  [Console]::Out.WriteLine('>>'+($r | ConvertTo-Json -Depth 5 -Compress)); [Console]::Out.Flush()
}
if ($env:FEATHERFALL_ASK) { Answer ([IO.File]::ReadAllText($env:FEATHERFALL_ASK)); exit }
$in=New-Object IO.StreamReader([Console]::OpenStandardInput())
while (($line=$in.ReadLine()) -ne $null) { if ($line.Trim()) { Answer $line; $Error.Clear(); [GC]::Collect(); [GC]::WaitForPendingFinalizers(); [GC]::Collect() } }
"""
