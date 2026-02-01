"""
Mesh Conversion Hub - Centralized Web UI
Flask-based web interface for batch mesh file conversion

Supported Conversions:
- PSK → STL
- FBX → GLB/OBJ/STL
- NR → OBJ/STL
- GLB → STL

Features:
- Real-time progress tracking with Server-Sent Events
- Web-based UI matching nouveau.html design
- JSON configuration management
- Live log output

Author: Mesh Training Hub Team
"""

from flask import Flask, render_template, jsonify, request, Response
import json
import os
import sys
import threading
import queue
import uuid
import subprocess
import logging
from pathlib import Path
from datetime import datetime

# Initialize Flask app
app = Flask(__name__)
app.config['SECRET_KEY'] = 'mesh-conversion-hub-secret-key'

# Global job tracking
jobs = {}  # job_id -> {'status': str, 'queue': Queue, 'result': dict, 'thread': Thread}

# Config file path
CONFIG_FILE = os.path.join(os.path.dirname(__file__), 'config.json')

# ============================================================================
# CONFIG MANAGEMENT
# ============================================================================

def load_config():
    """Load configuration from config.json"""
    try:
        if not os.path.exists(CONFIG_FILE):
            # Create default config
            default_config = {
                "paths": {
                    "psk_input": "X:\\Mesh_training\\Batchs",
                    "fbx_input": "X:\\Mesh_training\\Batchs",
                    "nr_input": "X:\\Mesh_training\\Batchs",
                    "glb_input": "X:\\Mesh_training\\Batchs",
                    "output": "X:\\Mesh_training\\Batchs\\Output"
                },
                "skip_if_exists": True,
                "validation_thresholds": {
                    "min_edge_length": 0.001,
                    "max_aspect_ratio": 30,
                    "min_triangle_area": 0.01
                }
            }
            save_config(default_config)
            return default_config

        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"Error loading config: {e}")
        return None


def save_config(config):
    """Save configuration to config.json"""
    try:
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=2)
        return True
    except Exception as e:
        print(f"Error saving config: {e}")
        return False


def validate_config(config):
    """Validate configuration structure"""
    required_keys = ['paths']
    required_paths = ['psk_input', 'nr_input', 'glb_input', 'output']

    for key in required_keys:
        if key not in config:
            raise ValueError(f"Missing config key: {key}")

    for path_key in required_paths:
        if path_key not in config['paths']:
            raise ValueError(f"Missing path: {path_key}")

    return True


# ============================================================================
# CONVERTER WRAPPERS
# ============================================================================

def run_psk_converter(config, progress_callback):
    """
    Run PSK to STL converter with progress callbacks

    Args:
        config: Configuration dictionary
        progress_callback: Function(current, total, message)

    Returns:
        dict: {'success': int, 'failed': int, 'skipped': int}
    """
    try:
        # Add current directory to path for imports
        sys.path.insert(0, os.path.dirname(__file__))

        from psk_to_stl_converter import PSKReader, write_stl_binary, sanitize_filename

        psk_input = config['paths']['psk_input']
        output_dir = config['paths']['output']
        os.makedirs(output_dir, exist_ok=True)

        # Find all PSK files
        files = list(Path(psk_input).rglob("*.psk"))
        total = len(files)

        if total == 0:
            progress_callback(0, 0, "No PSK files found")
            return {'success': 0, 'failed': 0, 'skipped': 0}

        success_count = 0
        fail_count = 0
        skip_count = 0

        progress_callback(0, total, f"Found {total} PSK files")

        for i, psk_path in enumerate(files):
            try:
                rel_path = psk_path.relative_to(psk_input)
            except ValueError:
                rel_path = Path(psk_path.name)

            safe_name = sanitize_filename(str(rel_path.with_suffix('')))
            output_path = Path(output_dir) / f"{safe_name}.stl"

            progress_callback(i, total, f"Converting {psk_path.name}")

            # Skip if exists
            if config.get('skip_if_exists', True) and output_path.exists():
                skip_count += 1
                continue

            # Convert
            try:
                reader = PSKReader(str(psk_path))
                if not reader.read_psk():
                    fail_count += 1
                    continue

                vertices, faces = reader.get_vertices_and_faces()

                if write_stl_binary(str(output_path), vertices, faces):
                    success_count += 1
                else:
                    fail_count += 1

            except Exception as e:
                progress_callback(i, total, f"Error: {psk_path.name} - {str(e)}")
                fail_count += 1

        progress_callback(total, total, f"Complete: {success_count} success, {fail_count} failed, {skip_count} skipped")
        return {'success': success_count, 'failed': fail_count, 'skipped': skip_count}

    except Exception as e:
        progress_callback(0, 0, f"Fatal error: {str(e)}")
        raise


def run_glb_converter(config, progress_callback):
    """Run GLB to STL converter with progress callbacks"""
    try:
        sys.path.insert(0, os.path.dirname(__file__))

        from glb_to_stl_converter import GLBReader, write_stl_binary, sanitize_filename

        glb_input = config['paths']['glb_input']
        output_dir = config['paths']['output']
        os.makedirs(output_dir, exist_ok=True)

        # Get thresholds from config or use defaults
        thresholds = config.get('validation_thresholds', {
            'min_vertex_count': 3,
            'min_face_count': 1,
            'min_edge_length': 0.001,
            'max_aspect_ratio': 30,
            'min_triangle_area': 0.00001
        })

        files = list(Path(glb_input).rglob("*.glb"))
        total = len(files)

        if total == 0:
            progress_callback(0, 0, "No GLB files found")
            return {'success': 0, 'failed': 0, 'skipped': 0}

        success_count = 0
        fail_count = 0
        skip_count = 0

        progress_callback(0, total, f"Found {total} GLB files")

        for i, glb_path in enumerate(files):
            try:
                rel_path = glb_path.relative_to(glb_input)
            except ValueError:
                rel_path = Path(glb_path.name)

            safe_name = sanitize_filename(str(rel_path.with_suffix('')))
            output_path = Path(output_dir) / f"{safe_name}.stl"

            progress_callback(i, total, f"Converting {glb_path.name}")

            if config.get('skip_if_exists', True) and output_path.exists():
                skip_count += 1
                continue

            try:
                reader = GLBReader(str(glb_path), thresholds)
                if not reader.load():
                    progress_callback(i, total, f"Failed to load: {glb_path.name}")
                    fail_count += 1
                    continue

                is_valid, reason = reader.validate_geometry()
                if not is_valid:
                    progress_callback(i, total, f"Validation failed - {glb_path.name}: {reason}")
                    fail_count += 1
                    continue

                vertices = reader.get_vertices()
                faces = reader.get_faces()

                progress_callback(i, total, f"Writing STL: {glb_path.name} ({len(vertices)} verts, {len(faces)} faces)")

                if write_stl_binary(str(output_path), vertices, faces, thresholds):
                    # Check if file size is suspiciously small (possible point cloud)
                    file_size = output_path.stat().st_size
                    expected_min_size = 84 + (100 * 50)  # Header + at least 100 triangles

                    if file_size < expected_min_size:
                        progress_callback(i, total, f"⚠ Warning: {glb_path.name} - Very small output ({file_size} bytes)")
                    else:
                        progress_callback(i, total, f"✓ Success: {glb_path.name} ({file_size:,} bytes)")

                    success_count += 1
                else:
                    progress_callback(i, total, f"✗ STL write failed: {glb_path.name}")
                    fail_count += 1

            except Exception as e:
                progress_callback(i, total, f"✗ Error: {glb_path.name} - {str(e)}")
                fail_count += 1

        progress_callback(total, total, f"Complete: {success_count} success, {fail_count} failed, {skip_count} skipped")
        return {'success': success_count, 'failed': fail_count, 'skipped': skip_count}

    except Exception as e:
        progress_callback(0, 0, f"Fatal error: {str(e)}")
        raise


def run_fbx_converter(config, progress_callback, output_format='stl'):
    """Run FBX converter with progress callbacks (uses trimesh - no Blender needed)"""
    try:
        sys.path.insert(0, os.path.dirname(__file__))

        from fbx_trimesh_converter import FBXConverter, sanitize_filename

        fbx_input = config['paths'].get('fbx_input', config['paths'].get('psk_input'))
        output_dir = config['paths']['output']
        os.makedirs(output_dir, exist_ok=True)

        files = list(Path(fbx_input).rglob("*.fbx"))
        total = len(files)

        if total == 0:
            progress_callback(0, 0, "No FBX files found")
            return {'success': 0, 'failed': 0, 'skipped': 0}

        success_count = 0
        fail_count = 0
        skip_count = 0

        progress_callback(0, total, f"Found {total} FBX files")

        for i, fbx_path in enumerate(files):
            try:
                rel_path = fbx_path.relative_to(fbx_input)
            except ValueError:
                rel_path = Path(fbx_path.name)

            safe_name = sanitize_filename(str(rel_path.with_suffix('')))
            output_path = Path(output_dir) / f"{safe_name}.{output_format}"

            progress_callback(i, total, f"Converting {fbx_path.name}")

            if config.get('skip_if_exists', True) and output_path.exists():
                skip_count += 1
                continue

            try:
                converter = FBXConverter(str(fbx_path))

                if not converter.load():
                    fail_count += 1
                    continue

                is_valid, reason = converter.validate_geometry()
                if not is_valid:
                    progress_callback(i, total, f"Invalid: {fbx_path.name} - {reason}")
                    fail_count += 1
                    continue

                # Export based on format
                if output_format.lower() == 'obj':
                    success = converter.export_obj(str(output_path))
                elif output_format.lower() == 'stl':
                    success = converter.export_stl(str(output_path))
                elif output_format.lower() == 'glb':
                    success = converter.export_glb(str(output_path))
                else:
                    success = False

                if success:
                    success_count += 1
                else:
                    fail_count += 1

            except Exception as e:
                progress_callback(i, total, f"Error: {fbx_path.name} - {str(e)}")
                fail_count += 1

        progress_callback(total, total, f"Complete: {success_count} success, {fail_count} failed, {skip_count} skipped")
        return {'success': success_count, 'failed': fail_count, 'skipped': skip_count}

    except Exception as e:
        progress_callback(0, 0, f"Fatal error: {str(e)}")
        raise


def run_nr_converter(config, progress_callback, output_format='stl'):
    """Run NR converter with progress callbacks"""
    try:
        sys.path.insert(0, os.path.dirname(__file__))

        # Import NR converter (would need to refactor nr_to_obj_stl_converter.py similarly)
        # For now, return a placeholder
        progress_callback(0, 1, "NR converter integration in progress")
        return {'success': 0, 'failed': 0, 'skipped': 0, 'message': 'NR converter coming soon'}

    except Exception as e:
        progress_callback(0, 0, f"Fatal error: {str(e)}")
        raise


# ============================================================================
# ASYNC CONVERTER EXECUTION
# ============================================================================

def run_converter_async(converter_func, config, **kwargs):
    """
    Run converter in background thread with progress tracking

    Args:
        converter_func: Converter function to run
        config: Configuration dict
        **kwargs: Additional arguments for converter

    Returns:
        str: job_id for tracking
    """
    job_id = str(uuid.uuid4())
    q = queue.Queue()
    result = {'status': 'running', 'data': None, 'error': None}

    def progress_callback(current, total, message):
        """Callback to send progress updates"""
        q.put({
            'current': current,
            'total': total,
            'message': message,
            'percent': int((current / total * 100)) if total > 0 else 0
        })

    def worker():
        """Worker thread function"""
        try:
            result['data'] = converter_func(config, progress_callback, **kwargs)
            result['status'] = 'completed'
            q.put({'status': 'completed', 'result': result['data']})
        except Exception as e:
            result['status'] = 'failed'
            result['error'] = str(e)
            q.put({'status': 'failed', 'error': str(e)})
        finally:
            q.put('DONE')

    thread = threading.Thread(target=worker, daemon=True)
    jobs[job_id] = {
        'queue': q,
        'result': result,
        'thread': thread,
        'started_at': datetime.now().isoformat()
    }

    thread.start()
    return job_id


# ============================================================================
# FLASK ROUTES
# ============================================================================

@app.route('/')
def index():
    """Serve main UI page"""
    return render_template('index.html')


@app.route('/api/config', methods=['GET'])
def get_config():
    """Get current configuration"""
    config = load_config()
    if config:
        return jsonify(config)
    else:
        return jsonify({'error': 'Failed to load config'}), 500


@app.route('/api/config', methods=['POST'])
def update_config():
    """Update configuration"""
    try:
        new_config = request.get_json()
        validate_config(new_config)

        if save_config(new_config):
            return jsonify({'success': True, 'message': 'Config saved successfully'})
        else:
            return jsonify({'success': False, 'message': 'Failed to save config'}), 500

    except ValueError as e:
        return jsonify({'success': False, 'message': f'Invalid config: {str(e)}'}), 400
    except Exception as e:
        return jsonify({'success': False, 'message': f'Error: {str(e)}'}), 500


@app.route('/api/convert/<converter_type>', methods=['POST'])
def start_conversion(converter_type):
    """Start a conversion job"""
    try:
        config = load_config()
        if not config:
            return jsonify({'success': False, 'message': 'Failed to load config'}), 500

        # Get output format from request (for FBX/NR)
        data = request.get_json() or {}
        output_format = data.get('output_format', 'stl').lower()

        # Select converter
        converter_map = {
            'psk': run_psk_converter,
            'glb': run_glb_converter,
            'fbx': lambda cfg, cb: run_fbx_converter(cfg, cb, output_format),
            'nr': lambda cfg, cb: run_nr_converter(cfg, cb, output_format)
        }

        if converter_type not in converter_map:
            return jsonify({'success': False, 'message': f'Unknown converter: {converter_type}'}), 400

        # Start async conversion
        job_id = run_converter_async(converter_map[converter_type], config)

        return jsonify({'success': True, 'job_id': job_id})

    except Exception as e:
        return jsonify({'success': False, 'message': f'Error: {str(e)}'}), 500


@app.route('/api/progress/<job_id>')
def progress_stream(job_id):
    """Server-Sent Events stream for progress updates"""
    if job_id not in jobs:
        return jsonify({'error': 'Job not found'}), 404

    def generate():
        """Generator for SSE stream"""
        q = jobs[job_id]['queue']

        while True:
            msg = q.get()

            if msg == 'DONE':
                # Send final result
                result = jobs[job_id]['result']
                yield f"data: {json.dumps({'status': result['status'], 'data': result.get('data'), 'error': result.get('error')})}\n\n"
                break

            yield f"data: {json.dumps(msg)}\n\n"

    return Response(generate(), mimetype='text/event-stream')


@app.route('/api/jobs', methods=['GET'])
def list_jobs():
    """List all jobs"""
    job_list = []
    for job_id, job_data in jobs.items():
        job_list.append({
            'job_id': job_id,
            'status': job_data['result']['status'],
            'started_at': job_data['started_at']
        })
    return jsonify(job_list)


@app.route('/api/open-folder', methods=['POST'])
def open_folder():
    """Open output folder in file explorer"""
    try:
        config = load_config()
        if not config:
            return jsonify({'success': False, 'message': 'Failed to load config'}), 500

        output_path = config['paths']['output']

        if not os.path.exists(output_path):
            os.makedirs(output_path, exist_ok=True)

        # Open folder in explorer
        if sys.platform == 'win32':
            os.startfile(output_path)
        elif sys.platform == 'darwin':  # macOS
            subprocess.run(['open', output_path])
        else:  # Linux
            subprocess.run(['xdg-open', output_path])

        return jsonify({'success': True})

    except Exception as e:
        return jsonify({'success': False, 'message': f'Error: {str(e)}'}), 500


# ============================================================================
# MAIN
# ============================================================================

if __name__ == '__main__':
    print("=" * 60)
    print("Mesh Conversion Hub")
    print("=" * 60)
    print("")
    print("Starting Flask server...")
    print("Open your browser to: http://localhost:5000")
    print("")
    print("Press Ctrl+C to stop")
    print("=" * 60)

    app.run(host='0.0.0.0', port=5000, debug=False, threaded=True)
