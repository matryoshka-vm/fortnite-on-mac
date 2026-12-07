# Save a PNG of the visible desktop (run on the interactive desktop via host-probe/vm-gui).
param([string]$Out = "C:\Users\Public\screen.png", [int]$Scale = 2)
Add-Type -AssemblyName System.Drawing, System.Windows.Forms
$b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
$small = New-Object System.Drawing.Bitmap $bmp, ([int]($b.Width / $Scale)), ([int]($b.Height / $Scale))
$small.Save($Out, [System.Drawing.Imaging.ImageFormat]::Png)
