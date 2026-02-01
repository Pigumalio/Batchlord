# Batchlord : Your pal, the mass conversion wizard for your mesh files.

This is a centralized web-based UI for batch mesh file conversion. Convert PSK, FBX, NR, and GLB files to STL, OBJ, or GLB formats with real-time progress tracking.

## Features

-  **PSK → STL** - Unreal Engine skeletal mesh conversion
-  **FBX → GLB/OBJ/STL** - Autodesk FBX format conversion
-  **NR → OBJ/STL** - NinjaRipper mesh conversion
-  **GLB → STL** - glTF Binary to STL conversion
-  **Real-time Progress** - Live progress bars and log output
-  **Web Interface** - Modern dark-themed browser UI
-  **Easy Configuration** - In-UI settings editor
-  **Quick Access** - One-click output folder opening

## Prerequisites

### 1. Python Installation

#### Download Python

1. Visit [python.org/downloads](https://www.python.org/downloads/)
2. Download **Python 3.11 or newer** (recommended: Python 3.11.x)
3. Run the installer

#### CRITICAL: Installation Options

**⚠️ IMPORTANT**: During installation, you MUST check these options:

- ✅ **"Add Python to PATH"** (bottom of installer window)
- ✅ **"Install for all users"** (if available)


#### Verify Installation

Open Command Prompt (cmd) and run:

```bash
python --version
```

Expected output:
```
Python 3.11.x
```

If you see `'python' is not recognized`, restart your computer and try again. If it still doesn't work, you need to add Python to PATH manually (see Troubleshooting section).

#### Find Your Python Installation Path

You'll need this for the configuration file. Run:

```bash
where python
```

Example output:
```
C:\Users\YourName\AppData\Local\Programs\Python\Python311\python.exe
C:\Program Files\Python311\python.exe
```

**Note the first path** - you'll need it for `config.json`.

### 2. Install Dependencies

1. Open Command Prompt or PowerShell
2. Navigate to the Batchs directory:

```bash
cd X:\Mesh_training\Batchlord
```

3. Install required Python packages:

```bash
pip install -r requirements.txt
```

Expected installation:
```
Installing collected packages: Flask, trimesh, numpy
Successfully installed Flask-3.0.0 numpy-1.26.0 trimesh-4.0.0
```

### 3. Blender Installation (Unstable, prefer pure the pure Python approach)

#### Download Blender

1. Visit [blender.org/download](https://www.blender.org/download/)
2. Download **Blender 5.0 or newer**
3. Install to default location

#### Find Blender Path

Default installation paths:

- **Windows**: `C:\Program Files\Blender Foundation\Blender 5.0\blender.exe`
- **Custom install**: Check your installation directory

You'll configure this path in the next step.

## Configuration

### Initial Setup

1. Open the `Batchs` directory: `X:\Mesh_training\Batchs`

2. Edit `config.json` with a text editor (Notepad, VSCode, etc.)

3. Update the following paths:

```json
{
  "python_path": "python",
  "blender_path": "C:\\Program Files\\Blender Foundation\\Blender 5.0\\blender.exe",
  "paths": {
    "psk_input": "X:\\Your\\PSK\\Files",
    "fbx_input": "X:\\Your\\FBX\\Files",
    "nr_input": "X:\\Your\\NR\\Files",
    "glb_input": "X:\\Your\\GLB\\Files",
    "output": "X:\\Your\\Output\\Directory"
  },
  "skip_if_exists": true,
  "validation_thresholds": {
    "min_edge_length": 0.001,
    "max_aspect_ratio": 30,
    "min_triangle_area": 0.01
  }
}
```

### Configuration Options

| Option | Description | Example |
|--------|-------------|---------|
| `python_path` | Python executable path | `"python"` or full path |
| `blender_path` | Blender executable path | `"C:\\Program Files\\Blender...\\blender.exe"` |
| `paths.psk_input` | Directory containing PSK files | `"X:\\Meshes\\PSK"` |
| `paths.fbx_input` | Directory containing FBX files | `"X:\\Meshes\\FBX"` |
| `paths.nr_input` | Directory containing NR files | `"X:\\Meshes\\NR"` |
| `paths.glb_input` | Directory containing GLB files | `"X:\\Meshes\\GLB"` |
| `paths.output` | Where converted files are saved | `"X:\\Output"` |
| `skip_if_exists` | Skip conversion if output exists | `true` or `false` |

**⚠️ Note**: Windows paths require double backslashes (`\\`) in JSON files.

### Python Path Configuration

There are two ways to configure `python_path`:

**Option 1: Simple (Recommended)**
```json
"python_path": "python"
```
This works if Python is in your PATH (which it should be if you followed installation steps).

**Option 2: Full Path**
```json
"python_path": "C:\\Users\\YourName\\AppData\\Local\\Programs\\Python\\Python311\\python.exe"
```
Use this if `python` command doesn't work or you have multiple Python installations.

## Usage

### Method 1: Batch File (Easiest)

1. Double-click **`start_mesh_hub.bat`**
2. A command window will open showing the server status
3. Your browser will automatically open to `http://localhost:5000`

### Method 2: Command Line

1. Open Command Prompt or PowerShell
2. Navigate to Batchs directory:
   ```bash
   cd X:\Batchlord
   ```
3. Run:
   ```bash
   python mesh_hub.py
   ```
4. Open your browser to: `http://localhost:5000`

### Converting Files

1. **Configure Paths**: Click "⚙️ Config" button to set input/output directories
2. **Select Converter**: Click the converter button (e.g., "🔄 PSK → STL")
3. **Choose Format**: For FBX/NR, select output format (GLB, OBJ, or STL)
4. **Watch Progress**: Real-time progress bar and log output show conversion status
5. **View Results**: Click "📂 Output" to open the output folder

### Stopping the Server

- Close the command window, or
- Press `Ctrl+C` in the command window

## Troubleshooting

### Python not found

**Error**: `'python' is not recognized as an internal or external command`

**Solutions**:

1. **Restart computer** - PATH changes require restart
2. **Use full path in config.json**:
   ```json
   "python_path": "C:\\Users\\YourName\\AppData\\Local\\Programs\\Python\\Python311\\python.exe"
   ```
3. **Add Python to PATH manually**:
   - Search "Environment Variables" in Windows
   - Edit "Path" under System Variables
   - Add Python installation directory
   - Restart computer

### Module not found

**Error**: `ModuleNotFoundError: No module named 'flask'`

**Solution**: Reinstall dependencies
```bash
pip install -r requirements.txt --force-reinstall
```

### Port already in use

**Error**: `Address already in use: Port 5000`

**Solutions**:

1. **Kill existing process** using port 5000
2. **Change port**: Edit `mesh_hub.py` line 573:
   ```python
   app.run(host='0.0.0.0', port=5001, debug=False, threaded=True)
   ```

### Blender not found

**Error**: Blender executable not found during FBX conversion

**Solutions**:

1. Verify Blender is installed
2. Update `blender_path` in config.json to match your installation:
   ```json
   "blender_path": "C:\\Program Files\\Blender Foundation\\Blender 5.0\\blender.exe"
   ```
3. Use full path, not relative path

### Conversion fails

**Issue**: Conversion starts but fails immediately

**Checks**:

1. **Input directory exists** and contains files
2. **Output directory is writable**
3. **Files are valid** mesh files (not corrupted)
4. **Check logs** in the UI for specific error messages

### Browser doesn't open

**Solution**: Manually navigate to `http://localhost:5000` in any browser

## Advanced Configuration

### Validation Thresholds

These settings filter out low-quality triangles (prevents "kite" artifacts):

```json
"validation_thresholds": {
  "min_edge_length": 0.001,     // Minimum edge length (units)
  "max_aspect_ratio": 30,       // Max triangle stretch ratio
  "min_triangle_area": 0.01     // Minimum triangle area
}
```

**Adjust if**:
- Models appear incomplete → Lower `max_aspect_ratio` (e.g., 50)
- Too much geometry filtered → Raise `min_edge_length` or `min_triangle_area`

### Batch Processing

The converter automatically processes **all files recursively** in the input directory:

```
X:\Meshes\PSK\
├── model1.psk          ✓ Converted
├── subfolder\
│   ├── model2.psk      ✓ Converted
│   └── model3.psk      ✓ Converted
└── another\
    └── model4.psk      ✓ Converted
```

## Directory Structure

```
X:\Mesh_training\Batchlord\
├── mesh_hub.py                 # Flask backend
├── config.json                 # Configuration file
├── requirements.txt            # Python dependencies
├── README.md                   # This file
├── start_mesh_hub.bat          # Quick launcher
├── templates/
│   └── index.html              # Web UI
├── static/
│   ├── style.css               # Styling
│   └── app.js                  # Frontend logic
├── psk_to_stl_converter.py     # PSK converter
├── glb_to_stl_converter.py     # GLB converter
├── fbx_converter_main.py       # FBX converter
├── blender_fbx_converter.py    # Blender script
└── nr_to_obj_stl_converter.py  # NR converter
```

## Technical Details

### Architecture

- **Backend**: Flask (Python web framework)
- **Frontend**: HTML/CSS/JavaScript
- **Progress**: Server-Sent Events (SSE) for real-time updates
- **Threading**: Background workers for non-blocking conversions
- **Config**: JSON file with validation

### Supported Formats

| Input | Output | Method |
|-------|--------|--------|
| PSK | STL | Direct binary conversion |
| FBX | GLB, OBJ, STL | Blender subprocess |
| NR | OBJ, STL | Direct binary conversion |
| GLB | STL | Trimesh + manual STL writer |

### Dependencies

- **Flask 3.0.0** - Web framework
- **trimesh 4.0.0** - Mesh processing library
- **numpy 1.26.0** - Numerical operations

## Support

### Common Questions

**Q: Can I run multiple conversions at once?**
A: No, conversions run sequentially. Wait for current conversion to finish.

**Q: Where are log files saved?**
A: Logs are displayed in the UI and not saved to disk by default.

**Q: Can I use this on Linux/Mac?**
A: Yes, but you'll need to adjust paths in config.json and ensure dependencies are installed.

**Q: How do I update the converters?**
A: The converters are separate Python files. Replace them with newer versions as needed.

## License

Personnal Use Only.

