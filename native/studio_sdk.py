"""Shared Qt Studio session over the existing PEE stdio IPC."""
import base64
from hashlib import sha256
from io import BytesIO
import json
import shutil
import sys
from pathlib import Path
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from PySide6.QtCore import QObject, Property, QProcess, QSaveFile, QSettings, QSize, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QImage, QImageReader, QPainter


class StudioBridge(QObject):
    changed = Signal()
    projectsChanged = Signal()
    boardsChanged = Signal()
    circuitComponentsChanged = Signal()
    messageChanged = Signal()
    errorChanged = Signal()
    eventsReceived = Signal(str, 'QVariantList')
    resultsChanged = Signal()
    jobChanged = Signal()
    sourceDraftFinished = Signal(str, 'QVariantMap', 'QVariantMap')
    firmwareInspectionFinished = Signal('QVariantMap', 'QVariantMap')
    firmwareDiffFinished = Signal('QVariantMap', 'QVariantMap')
    firmwareExportFinished = Signal(str)
    firmwareScaffoldFinished = Signal('QVariantMap', 'QVariantMap')
    packagesChanged = Signal()
    workspaceRecoveryFinished = Signal('QVariantMap', 'QVariantMap')
    restoredWorkspaceRequested = Signal(str)
    projectHistoryFinished = Signal('QVariantMap', 'QVariantMap')
    projectRestoreFinished = Signal('QVariantMap', 'QVariantMap')
    scenarioSaved = Signal(str, int)
    studioDocumentSaved = Signal(str, str, str)
    scenarioFinished = Signal()
    digitalSaved = Signal(str, int)
    digitalSaveFinished = Signal()
    circuitPositionSaved = Signal(str, str, float, float)
    circuitPositionFailed = Signal(str, str, str)

    def __init__(self, data, parent=None, *, autostart=True):
        super().__init__(parent)
        self._snapshot = {}
        self._projects = []
        self._boards = []
        self._circuit_components = []
        self._circuit_pins = {}
        self._message = 'Starting PEE'
        self._error = {}
        self._results = {}
        self._source_revision = None
        self._firmware_inspection = None
        self._job = {}
        self._packages = {}
        self._polling_job = False
        self._shown_result = None
        self._closed = False
        self._failed = False
        self._generation = 0
        self._selecting = False
        self._creating = False
        self._syncing = False
        self._cursor = 0
        self._sequence = 0
        self._pending = {}
        self._buffer = b''
        self._layout = QSettings(str(Path(data) / 'native-workspace.ini'), QSettings.Format.IniFormat, self)

        self.timer = QTimer(self)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self.refresh)
        self.timer.timeout.connect(self._poll_tool_job)
        self.process = QProcess(self)
        self.process.setWorkingDirectory(str(Path(__file__).resolve().parents[1]))
        self.process.readyReadStandardOutput.connect(self._receive)
        self.process.started.connect(self._started)
        self.process.errorOccurred.connect(
            lambda _: self._disconnect('PEE process error: ' + self.process.errorString())
        )
        self.process.finished.connect(
            lambda code, _: self._disconnect(f'PEE process exited ({code}).')
        )
        self._data = str(data)
        if autostart:
            self.start()

    def start(self):
        if self._closed or self._failed or self.process.state() != QProcess.NotRunning:
            return
        self.process.start(sys.executable, ['-m', 'engine.native_ipc', '--data', self._data])

    @Property('QVariantMap', notify=changed)
    def snapshot(self):
        return self._snapshot

    @Property('QVariantList', notify=projectsChanged)
    def projects(self):
        return self._projects

    @Property('QVariantList', notify=boardsChanged)
    def boards(self):
        return self._boards

    def _board_catalog(self, boards):
        self._boards = boards
        self.boardsChanged.emit()

    @Property('QVariantList', notify=circuitComponentsChanged)
    def circuitComponents(self):
        return self._circuit_components

    @Property('QVariantMap', notify=circuitComponentsChanged)
    def circuitPins(self):
        return self._circuit_pins

    def _circuit_component_catalog(self, catalog):
        self._circuit_components = catalog['primitives']
        self._circuit_pins = catalog['pins']
        self.circuitComponentsChanged.emit()

    @Property('QVariantMap', notify=errorChanged)
    def error(self):
        return self._error

    @Property('QVariantMap', notify=resultsChanged)
    def results(self):
        return self._results

    @Property('QVariantMap', notify=jobChanged)
    def job(self):
        return self._job

    @Property('QVariantMap', notify=packagesChanged)
    def packages(self):
        return self._packages

    @Slot(str, str)
    def workspaceRecovery(self, action, archive):
        if action not in ('workspaceBackups', 'createWorkspaceBackup', 'restoreWorkspaceBackup', 'openWorkspaceCopy'):
            return
        params = {'name': archive} if action in ('restoreWorkspaceBackup', 'openWorkspaceCopy') else {}
        self._request_workspace_recovery(action, params)

    @Slot(QUrl)
    def importWorkspaceBackup(self, url):
        if not url.isLocalFile():
            self.workspaceRecoveryFinished.emit({}, {'code': 'invalid_path', 'message': 'Choose a local workspace backup file.'})
            return
        self._request_workspace_recovery('importWorkspaceBackup', {'path': url.toLocalFile()})

    def _request_workspace_recovery(self, action, params):
        def finished(result):
            self.workspaceRecoveryFinished.emit(result, {})
            if 'opened' in result:
                self.restoredWorkspaceRequested.emit(result['opened'])

        self._request(action, params, finished,
                      lambda error: self.workspaceRecoveryFinished.emit({}, error),
                      scoped=False)

    @Slot(str, QUrl)
    def exportWorkspaceBackup(self, name, url):
        if not url.isLocalFile():
            self.workspaceRecoveryFinished.emit({}, {'code': 'invalid_path', 'message': 'Choose a local ZIP destination.'})
            return
        self._request_workspace_recovery('exportWorkspaceBackup', {'name': name, 'path': url.toLocalFile()})

    @Slot(str, int, bool)
    def readProjectHistory(self, project_id, revision, detail):
        def failed(error):
            self.projectHistoryFinished.emit({}, error)

        if self._check_revision(project_id, self._snapshot.get('revision'), failed):
            method = 'projectRevision' if detail else 'projectRevisions'
            params = {'project_id': project_id}
            if detail:
                params['revision'] = revision
            else:
                params['before'] = revision or None
            self._request(method, params, lambda result: self.projectHistoryFinished.emit(result, {}), failed)

    @Slot(str, int, int)
    def restoreProjectRevision(self, project_id, current_revision, archived_revision):
        self.command('RestoreRevision', {'revision': archived_revision},
                     project_id=project_id, revision=current_revision,
                     saved=lambda snapshot: self.projectRestoreFinished.emit(snapshot, {}),
                     failed=lambda error: self.projectRestoreFinished.emit({}, error))

    def _catalog(self, value):
        self._packages = value
        self.packagesChanged.emit()
        self._clear_error()

    @Slot()
    def refreshPackages(self):
        self._request('packageCatalog', {}, self._catalog, scoped=False)

    @Slot(str)
    def importPackageBundle(self, name):
        self._request('packageImport', {'bundle': name}, self._catalog, scoped=False)

    @Slot(str, str, str)
    def changePackage(self, action, name, version):
        self._request('packageChange', {'action': action, 'generation': self._packages.get('generation'),
                                        'name': name or None, 'version': version or None},
                      self._catalog, scoped=False)

    @Slot(str, str, 'QVariantList', bool)
    def packagePermission(self, name, digest, permissions, allow):
        args = {'project_id': self._snapshot.get('id'), 'expected_revision': self._snapshot.get('revision'),
                'name': name, 'digest': digest, 'permissions': permissions, 'allow': allow}
        def accepted(_):
            self._clear_error()
            self._message_text('Extension permission granted.' if allow else 'Extension permission revoked.')
        self._request('packagePermission', args, accepted)

    @Slot(str, str)
    def runExtension(self, name, digest):
        self._analyze('packageExecute', name=name, digest=digest)

    @Property(str, notify=messageChanged)
    def status(self):
        return self._message

    @Property('QVariantList', notify=changed)
    def actuators(self):
        return self._snapshot.get('scenario_channels', {}).get('actuators', [])

    @Property('QVariantList', notify=changed)
    def sensors(self):
        return self._snapshot.get('scenario_channels', {}).get('sensors', [])

    def _message_text(self, message):
        self._shown_result = None
        self._message = message
        self.messageChanged.emit()

    def _report(self, error):
        self._error = error
        self.errorChanged.emit()
        self._message_text(error['message'])

    def _clear_error(self):
        if self._error:
            self._error = {}
            self.errorChanged.emit()

    def _request(self, method, params, receive, failed=None, *, scoped=True):
        failed = failed or self._report
        if self._closed or self._failed or self.process.state() != QProcess.Running:
            failed({'code': 'disconnected', 'message': 'PEE is disconnected.'})
            return
        self._sequence += 1
        identifier = self._sequence
        generation = self._generation if scoped else None
        try:
            line = json.dumps({'id': identifier, 'method': method, 'params': params},
                              allow_nan=False).encode() + b'\n'
        except (ValueError, TypeError) as error:
            failed({'code': 'invalid_request', 'message': str(error)})
            return
        self._pending[identifier] = (generation, receive, failed)
        if self.process.write(line) != len(line):
            self._disconnect('Could not send request to PEE.')

    def _receive(self):
        incoming = self.process.readAllStandardOutput()
        if self._closed or self._failed:
            return
        self._buffer += bytes(incoming)
        while not self._closed and not self._failed and b'\n' in self._buffer:
            line, self._buffer = self._buffer.split(b'\n', 1)
            try:
                response = json.loads(line)
                identifier = response['id']
                if identifier is not None and type(identifier) is not int:
                    raise ValueError('Invalid response identifier.')
                if 'error' in response:
                    error = response['error']
                    if not isinstance(error['code'], str) or not isinstance(error['message'], str):
                        raise ValueError('Invalid error response.')
                else:
                    response['result']
            except (ValueError, KeyError, TypeError):
                self._disconnect('Invalid PEE response.', 'invalid_response')
                return
            request = self._pending.pop(identifier, None)
            if request is None:
                if identifier is None and 'error' in response:
                    self._disconnect(error['message'], error['code'])
                continue
            generation, receive, failed = request
            if generation is None or generation == self._generation:
                if 'error' in response:
                    failed(error)
                else:
                    receive(response['result'])

    def _disconnect(self, message, code='disconnected'):
        if self._closed or self._failed:
            return
        self._failed = True
        self.timer.stop()
        self._buffer = b''
        pending, self._pending = self._pending, {}
        error = {'code': code, 'message': message}
        for generation, _, failed in pending.values():
            if generation is None or generation == self._generation:
                failed(error)
        self._report(error)
        self.process.closeWriteChannel()

    def _started(self):
        if self._closed:
            return
        self._request('projects', {}, self._listed, scoped=False)
        self._request('boardCatalog', {}, self._board_catalog, scoped=False)
        self._request('circuitComponentCatalog', {}, self._circuit_component_catalog, scoped=False)
        self.timer.start()

    def _listed(self, projects):
        self._projects = projects
        self.projectsChanged.emit()
        if projects and not self._snapshot and not self._selecting:
            saved = self._layout.value('activeProject', '', type=str)
            self.selectProject(saved if any(project['id'] == saved for project in projects) else projects[0]['id'])
        elif not projects:
            self._message_text('Create a project to begin.')

    @Slot(str)
    def createProject(self, name):
        if self._selecting:
            return
        self._creating = self._selecting = True

        def created(snapshot):
            self._creating = False
            self.selectProject(snapshot['id'])

        def failed(error):
            self._creating = False
            self._selecting = False
            self._report(error)

        self._request('createProject', {'name': name}, created, failed)

    def _read_snapshot(self, identity, receive, failed=None):
        self._request('snapshot', {'project_id': identity}, receive, failed)

    @Slot(str)
    def selectProject(self, identity):
        if self._creating:
            return
        self._generation += 1
        self._pending = {key: request for key, request in self._pending.items() if request[0] is None}
        self._selecting = True
        self._syncing = False
        self._job = {}
        self._polling_job = False
        self.jobChanged.emit()
        self.scenarioFinished.emit()

        def selected(snapshot):
            self._selecting = False
            if self._snapshot.get('id') != snapshot['id']:
                self._cursor = 0
                self._source_revision = None
                self._firmware_inspection = None
            self._clear_error()
            self._accept(snapshot)
            self._layout.setValue('activeProject', snapshot['id'])
            self._layout.sync()
            self._poll_tool_job(force=True)

        def failed(error):
            self._selecting = False
            self._report(error)

        self._read_snapshot(identity, selected, failed)

    def _accept(self, snapshot):
        previous = self._snapshot
        if previous.get('id') == snapshot['id'] and previous['revision'] >= snapshot['revision']:
            return
        self._snapshot = {key: value for key, value in snapshot.items() if key != 'validation'}
        listed = next((project for project in self._projects if project['id'] == snapshot['id']), None)
        if listed is None or listed['model']['metadata']['name'] != snapshot['model']['metadata']['name']:
            self._projects = [project for project in self._projects if project['id'] != snapshot['id']] + [self._snapshot]
            self._projects.sort(key=lambda project: project['id'])
            self.projectsChanged.emit()
        self._update_results()
        if self._shown_result is None and not self._error:
            self._message_text(f"Project revision {snapshot['revision']}")
        self.changed.emit()

    @Slot()
    def refresh(self):
        if self._closed or self._failed or self._selecting or self._syncing or not self._snapshot:
            return
        identity = self._snapshot['id']
        self._syncing = True

        def failed(error):
            self._syncing = False
            self._report(error)

        def publish(events):
            self._syncing = False
            if events:
                self._cursor = events[-1]['sequence']
                self.eventsReceived.emit(identity, events)

        def received(events):
            if events and events[-1]['revision'] > self._snapshot['revision']:
                def synchronized(snapshot):
                    self._accept(snapshot)
                    publish(events)

                self._read_snapshot(identity, synchronized, failed)
            else:
                publish(events)

        self._request('events', {'project_id': identity, 'after': self._cursor}, received, failed)

    def _check_revision(self, project_id, revision, failed):
        if self._closed or self._failed:
            failed({'code': 'disconnected', 'message': 'PEE is disconnected.'})
            return False
        if self._selecting or project_id != self._snapshot.get('id') or revision != self._snapshot.get('revision'):
            failed({'code': 'conflict', 'message': 'Project revision changed. Review the draft before saving.'})
            return False
        return True

    def command(self, name, arguments, *, project_id=None, revision=None, saved=None, failed=None):
        """Apply a PEE command, optionally pinned to the revision an editor loaded."""
        failed = failed or self._report
        if project_id is None:
            project_id = self._snapshot.get('id')
            revision = self._snapshot.get('revision')
        if not project_id or not self._check_revision(project_id, revision, failed):
            if not project_id:
                failed({'code': 'no_project', 'message': 'Select a project first.'})
            return

        def accepted(snapshot):
            self._clear_error()
            self._accept(snapshot)
            if saved:
                saved(snapshot)

        def rejected(error):
            failed(error)
            if error['code'] == 'conflict':
                self.refresh()

        request = {'expected_revision': revision, 'command': name, 'arguments': arguments}
        self._request('command', {'project_id': project_id, 'request': request}, accepted, rejected)

    @Slot(str)
    def rename(self, name):
        self.command('RenameProject', {'name': name})

    @Slot(str, str, int)
    def replaceBoard(self, board, project_id, revision):
        self.command('ReplaceBoard', {'board': board}, project_id=project_id, revision=revision)

    @Slot(str, int, 'QVariantList')
    def saveBreadboards(self, project_id, revision, boards):
        if self._check_revision(project_id, revision, self._report):
            nets = self._snapshot['model']['circuit']['nets']
            self.command('ReplaceCircuit', {'nets': nets, 'breadboards': boards},
                         project_id=project_id, revision=revision)

    @Slot(str, int, 'QVariantList')
    def saveCircuitNets(self, project_id, revision, nets):
        if self._check_revision(project_id, revision, self._report):
            boards = self._snapshot['model']['circuit']['breadboards']
            self.command('ReplaceCircuit', {'nets': nets, 'breadboards': boards},
                         project_id=project_id, revision=revision)

    @Slot(str, int, str, str, 'QVariantMap')
    def saveCircuitComponent(self, project_id, revision, identity, profile, parameters):
        arguments = {'id': identity, 'parameters': parameters}
        if profile:
            arguments['profile'] = profile
        self.command('AddCircuitComponent' if profile else 'SetCircuitComponentParameters', arguments,
                     project_id=project_id, revision=revision)

    @Slot(str, int, str)
    def removeCircuitComponent(self, project_id, revision, identity):
        self.command('RemoveCircuitComponent', {'id': identity}, project_id=project_id, revision=revision)

    @Slot(str, str, int, str)
    def saveStudioDocument(self, section, project_id, revision, document):
        contracts = {'display': ('ReplaceDisplayDesigns', 'designs'), 'gps': ('ConfigureGPS', 'configuration'),
                     'communication': ('ConfigureMQTT', 'configuration'), 'pcb': ('ReplacePCBLayout', 'layout')}
        try:
            command, field = contracts[section]
            value = json.loads(document)
        except (KeyError, ValueError):
            self._report({'code': 'invalid_request', 'message': 'Enter a valid JSON Studio document.'})
            return
        def saved(snapshot):
            self.studioDocumentSaved.emit(section, snapshot['id'], document)
            self._message_text(f"Saved at revision {snapshot['revision']}.")

        self.command(command, {field: value}, project_id=project_id, revision=revision, saved=saved)

    @Slot(result=str)
    def newRuleIdentity(self):
        return uuid4().hex

    @Slot(str, int, 'QVariantList', int)
    def saveScenario(self, project_id, revision, rules, interval):
        def saved(snapshot):
            errors = snapshot.get('validation', {}).get('errors', [])
            message = 'Draft saved. ' + ' '.join(errors) if errors else f"Scenario saved at revision {snapshot['revision']}"
            self._message_text(message)
            self.scenarioSaved.emit(snapshot['id'], snapshot['revision'])
            self.scenarioFinished.emit()

        def failed(error):
            self._report(error)
            self.scenarioFinished.emit()

        self.command('ReplaceScenario', {'rules': rules, 'interval': interval},
                     project_id=project_id, revision=revision, saved=saved, failed=failed)

    def _is_stale(self, result):
        source_revision = result['evidence'].get('source_revision')
        return (result['project_id'] != self._snapshot.get('id')
                or result['semantic_hash'] != self._snapshot.get('semantic_hash')
                or (source_revision is not None and self._source_revision is not None
                    and source_revision != self._source_revision)
                or (result['kind'] == 'deployment'
                    and result['evidence'].get('scope') == 'fpga-deployment-preflight'
                    and result['revision'] != self._snapshot.get('revision')))

    @Slot(str, int, 'QVariantMap')
    def saveDigitalDesign(self, project_id, revision, design):
        def accepted(snapshot):
            self.digitalSaved.emit(snapshot['id'], snapshot['revision'])
            self.digitalSaveFinished.emit()

        def rejected(error):
            self._report(error)
            self.digitalSaveFinished.emit()

        self.command('ReplaceDigitalDesign', {'design': design}, project_id=project_id,
                     revision=revision, saved=accepted, failed=rejected)

    def _update_results(self):
        if not self._results:
            return
        results = {kind: {**result, 'stale': self._is_stale(result)}
                   for kind, result in self._results.items() if result['project_id'] == self._snapshot['id']}
        if results != self._results:
            self._results = results
            if self._shown_result in results:
                self._show_result(self._shown_result)
            else:
                self._shown_result = None
            self.resultsChanged.emit()

    def _show_result(self, kind):
        result = self._results[kind]
        if result['stale']:
            self._message = f"Stale {kind} result from revision {result['revision']}. Run it again for the current inputs."
        elif kind == 'digital':
            self._message = f"{result['evidence']['scope']} completed at revision {result['revision']}."
        elif kind == 'deployment' and result['evidence'].get('scope') == 'fpga-deployment-preflight':
            self._message = result['evidence']['reason']
        else:
            self._message = json.dumps(result, ensure_ascii=False)
        self._shown_result = kind
        self.messageChanged.emit()

    def _analyze(self, method, **arguments):
        if not self._snapshot:
            self._report({'code': 'no_project', 'message': 'Select a project first.'})
            return
        identity = self._snapshot['id']
        revision = self._snapshot['revision']
        if not self._check_revision(identity, revision, self._report):
            return

        def recorded(result):
            def checked(snapshot):
                self._clear_error()
                self._accept(snapshot)
                kind = result['kind']
                self._results[kind] = {**result, 'stale': result['stale'] or self._is_stale(result)}
                self._show_result(kind)
                self.resultsChanged.emit()

            self._read_snapshot(identity, checked)

        self._request(method, {'project_id': identity, 'expected_revision': revision, **arguments}, recorded)

    @Slot(str)
    def execute(self, method):
        if method not in ('validate', 'firmware', 'circuit'):
            self._report({'code': 'unsupported_operation', 'message': 'Unsupported engineering operation.'})
            return
        self._analyze(method)

    @Slot(str, 'QVariantMap')
    def executeTool(self, operation, arguments):
        self._analyze('tool', operation=operation, arguments=arguments)

    @Slot('QVariantMap', bool)
    def runSpice(self, analysis, source_only):
        analysis = dict(analysis)
        points = analysis.get('points')
        if isinstance(points, float) and points.is_integer():
            analysis['points'] = int(points)
        self.executeTool('spice-netlist' if source_only else 'spice', {'analysis': analysis})

    @Slot(QUrl, bool)
    def exportSpice(self, url, netlist_only):
        result = self._results.get('electrical')
        try:
            if not result or result['stale'] or self._is_stale(result) or not url.isLocalFile():
                raise ValueError('Choose a local file and a current SPICE result.')
            evidence = result['evidence']
            source = evidence.get('netlist', '').encode('ascii')
            if not source or sha256(source).hexdigest() != evidence.get('netlist_sha256'):
                raise ValueError('The current result has no verified SPICE netlist.')
            content = source if netlist_only else (json.dumps(result, indent=2, allow_nan=False) + '\n').encode('utf-8')
            output = QSaveFile(url.toLocalFile())
            if not output.open(QSaveFile.OpenModeFlag.WriteOnly):
                raise OSError(output.errorString())
            if output.write(content) != len(content) or not output.commit():
                raise OSError(output.errorString())
            self._clear_error()
            self._message_text(f'Saved SPICE evidence from revision {result["revision"]}.')
        except (ValueError, OSError) as error:
            self._report({'code': 'spice_export_failed', 'message': str(error)})

    @Slot(QUrl, str, int, int, result='QVariantMap')
    def displayImage(self, url, background, width, height):
        backdrop = QColor(background)
        if not url.isLocalFile() or not backdrop.isValid() or not (1 <= width <= 64 and 1 <= height <= 64):
            self._report({'code': 'invalid_image', 'message': 'Choose a local image and valid display dimensions.'})
            return {}
        reader = QImageReader(url.toLocalFile())
        size = reader.size()
        if not size.isValid() or size.isEmpty() or size.width() * size.height() > 16_000_000:
            self._report({'code': 'invalid_image', 'message': 'Choose a supported image with at most 16 million pixels.'})
            return {}
        if size.width() > width or size.height() > height:
            size.scale(QSize(width, height), Qt.AspectRatioMode.KeepAspectRatio)
            reader.setScaledSize(QSize(max(1, size.width()), max(1, size.height())))
        image = reader.read()
        if image.isNull() or image.width() > width or image.height() > height:
            self._report({'code': 'invalid_image', 'message': 'The image could not be decoded at display size.'})
            return {}
        flattened = QImage(image.size(), QImage.Format.Format_RGB32)
        flattened.fill(backdrop)
        painter = QPainter(flattened)
        painter.drawImage(0, 0, image)
        painter.end()
        data = bytearray()
        for y in range(flattened.height()):
            for x in range(flattened.width()):
                pixel = flattened.pixel(x, y)
                rgb565 = ((pixel >> 8) & 0xF800) | ((pixel >> 5) & 0x07E0) | ((pixel >> 3) & 0x1F)
                data.extend(rgb565.to_bytes(2, 'big'))
        return {'format': 'rgb565', 'width': image.width(), 'height': image.height(), 'data': data.hex()}

    @Slot(QUrl, str, int, str)
    def importPcbTracks(self, url, project_id, revision, result_id):
        result = self._results.get('pcb')
        if (not result or result['id'] != result_id or result['stale'] or self._is_stale(result)
                or not url.isLocalFile()):
            self._report({'code': 'pcb_import_failed', 'message': 'Choose an edited board and its current KiCad export.'})
            return
        if not self._check_revision(project_id, revision, self._report):
            return

        def accepted(snapshot):
            self._clear_error()
            self._accept(snapshot)
            self._message_text(f'Imported KiCad tracks at revision {snapshot["revision"]}.')

        self._request('importPcbTracks', {'project_id': project_id, 'expected_revision': revision,
                                        'base_result_id': result_id, 'path': url.toLocalFile()}, accepted)

    @Slot(str, int)
    def clearPcbTracks(self, project_id, revision):
        self.command('ClearKiCadTracks', {}, project_id=project_id, revision=revision)

    @Slot(str, int, str, 'QVariantMap')
    def addPcbTrack(self, project_id, revision, result_id, track):
        def integer_if_exact(value):
            return int(value) if isinstance(value, float) and value.is_integer() else value

        track = dict(track)
        for field in ('start_nm', 'end_nm'):
            if isinstance(track.get(field), list):
                track[field] = [integer_if_exact(value) for value in track[field]]
        if 'width_nm' in track:
            track['width_nm'] = integer_if_exact(track['width_nm'])
        self.command('AddKiCadTrack', {'base_result_id': result_id, 'track': track},
                     project_id=project_id, revision=revision)

    @Slot(QUrl)
    def exportPcb(self, url):
        result = self._results.get('pcb')
        try:
            if not result or result['stale'] or self._is_stale(result) or not url.isLocalFile():
                raise ValueError('Choose a local file and a current PCB result.')
            artifact = result['evidence']['artifact']
            if artifact['name'] != 'project.kicad_pcb':
                raise ValueError('The current result does not contain a KiCad board.')
            content = base64.b64decode(artifact['content'], validate=True)
            if len(content) != artifact['bytes'] or sha256(content).hexdigest() != artifact['sha256']:
                raise ValueError('PCB artifact integrity check failed.')
            output = QSaveFile(url.toLocalFile())
            if not output.open(QSaveFile.OpenModeFlag.WriteOnly):
                raise OSError(output.errorString())
            if output.write(content) != len(content) or not output.commit():
                raise OSError(output.errorString())
            self._clear_error()
            self._message_text(f'Saved PCB from revision {result["revision"]}.')
        except (ValueError, OSError, KeyError, TypeError) as error:
            self._report({'code': 'pcb_export_failed', 'message': str(error)})

    @Slot(QUrl)
    def exportSchematic(self, url):
        self._export_kicad_bundle(url, fabrication=False)

    @Slot(QUrl)
    def exportFabrication(self, url):
        self._export_kicad_bundle(url, fabrication=True)

    def _export_kicad_bundle(self, url, *, fabrication):
        kind = 'fabrication' if fabrication else 'schematic'
        result = self._results.get('pcb')
        try:
            if not result or result['stale'] or self._is_stale(result) or not url.isLocalFile():
                raise ValueError(f'Choose a local file and a current {kind} result.')
            evidence = result['evidence']
            artifacts = evidence.get(kind + '_artifacts', [])
            names = {item['name'] for item in artifacts}
            if fabrication:
                complete = (evidence.get('scope') == 'kicad-fabrication-export'
                            and all(evidence.get(check, {}).get('state') == 'passed' for check in ('erc', 'drc'))
                            and sum(name.endswith('.gbr') for name in names) == 9
                            and any(name.endswith('.drl') for name in names)
                            and {'placement.csv', 'bom.csv'} <= names)
            else:
                complete = names == {'project.kicad_sch', 'project.kicad_pro', 'primitives.kicad_sym',
                                     'sym-lib-table', 'fp-lib-table', 'netlist.xml'}
            if not complete or len(artifacts) != len(names) or any(
                not name or '/' in name or '\\' in name or name in ('.', '..', 'paranode-fabrication.json')
                for name in names
            ):
                raise ValueError(f'The current result does not contain a complete {kind} bundle.')
            buffer = BytesIO()
            with ZipFile(buffer, 'w', ZIP_DEFLATED) as archive:
                for item in artifacts:
                    content = base64.b64decode(item['content'], validate=True)
                    if len(content) != item['bytes'] or sha256(content).hexdigest() != item['sha256']:
                        raise ValueError(f'{kind.title()} artifact integrity check failed.')
                    archive.writestr(item['name'], content)
                if fabrication:
                    manifest = {
                        'schema': 1,
                        'project_id': result['project_id'],
                        'project_revision': result['revision'],
                        'semantic_hash': result['semantic_hash'],
                        'mapping_sha256': evidence['mapping_sha256'],
                        'tool': evidence['tool'],
                        'erc': {key: evidence['erc'][key] for key in
                                ('state', 'report_sha256', 'schematic_sha256')},
                        'drc': {key: evidence['drc'][key] for key in
                                ('state', 'report_sha256', 'board_sha256')},
                        'physical_verified': evidence['physical_verified'],
                        'manufacturing_ready': evidence['manufacturing_ready'],
                        'files': [{key: item[key] for key in ('name', 'bytes', 'sha256')} for item in artifacts],
                    }
                    archive.writestr('paranode-fabrication.json', json.dumps(manifest, indent=2) + '\n')
            content = buffer.getvalue()
            output = QSaveFile(url.toLocalFile())
            if not output.open(QSaveFile.OpenModeFlag.WriteOnly):
                raise OSError(output.errorString())
            if output.write(content) != len(content) or not output.commit():
                raise OSError(output.errorString())
            self._clear_error()
            self._message_text(f'Saved {kind} from revision {result["revision"]}.')
        except (ValueError, OSError, KeyError, TypeError) as error:
            self._report({'code': kind + '_export_failed', 'message': str(error)})

    @Slot(QUrl, str, bool)
    def exportDigitalArtifact(self, url, field, view_waveform):
        result = self._results.get('digital')
        try:
            if not result or result['stale'] or self._is_stale(result) or not url.isLocalFile():
                raise ValueError('Choose a local file and a current digital result.')
            if field not in ('source', 'netlist', 'bitstream', 'vcd'):
                raise ValueError('Unsupported digital artifact.')
            evidence = result['evidence']
            value = evidence.get(field)
            if not value:
                raise ValueError('The current result does not contain that artifact.')
            content = base64.b64decode(value, validate=True) if field == 'bitstream' else value.encode('utf-8')
            if sha256(content).hexdigest() != evidence.get(field + '_sha256'):
                raise ValueError('Digital artifact integrity check failed.')
            if view_waveform:
                viewer = shutil.which('gtkwave') if field == 'vcd' else None
                if not viewer or Path(viewer).suffix.lower() in ('.bat', '.cmd'):
                    raise ValueError('A native GTKWave executable is required to open the VCD.')
            destination = url.toLocalFile()
            output = QSaveFile(destination)
            if not output.open(QSaveFile.OpenModeFlag.WriteOnly):
                raise OSError(output.errorString())
            if output.write(content) != len(content) or not output.commit():
                raise OSError(output.errorString())
            if view_waveform and not QProcess.startDetached(viewer, [destination])[0]:
                raise OSError('VCD saved, but GTKWave could not be started.')
            self._clear_error()
            self._message_text(f'Saved {field} from revision {result["revision"]}.')
        except (ValueError, OSError) as error:
            self._report({'code': 'digital_export_failed', 'message': str(error)})

    def _accept_job(self, job):
        job = job or {}
        if self._job == job:
            return
        previous = self._job
        self._job = job
        self.jobChanged.emit()
        if job.get('state') == 'running' or not job:
            return
        if job.get('result_id') and (previous.get('result_id') != job['result_id']):
            def recorded(result):
                kind = result['kind']
                self._results[kind] = {**result, 'stale': result['stale'] or self._is_stale(result)}
                self._show_result(kind)
                self.resultsChanged.emit()

            self._request('jobResult', {'project_id': job['project_id'], 'id': job['result_id']}, recorded)
        elif job.get('state') != previous.get('state'):
            self._message_text(job.get('error', job['state']))

    def _poll_tool_job(self, force=False):
        if (self._closed or self._failed or self._selecting or not self._snapshot or self._polling_job
                or (not force and self._job.get('state') != 'running')):
            return
        self._polling_job = True

        def received(job):
            self._polling_job = False
            self._accept_job(job)

        def failed(error):
            self._polling_job = False
            self._report(error)

        self._request('jobStatus', {'project_id': self._snapshot['id']}, received, failed)

    @Slot(str, 'QVariantMap')
    def startToolJob(self, operation, arguments):
        identity, revision = self._snapshot.get('id'), self._snapshot.get('revision')
        if not identity or not self._check_revision(identity, revision, self._report):
            return
        self._clear_error()
        self._request('jobStart', {'project_id': identity, 'expected_revision': revision,
                                  'operation': operation, 'arguments': arguments}, self._accept_job)

    def _source_request(self, method, project_id, arguments):
        def received(draft):
            self._source_revision = draft['history'][0]['revision'] if draft['history'] else 0
            self._update_results()
            self.sourceDraftFinished.emit(project_id, draft, {})

        def failed(error):
            self.sourceDraftFinished.emit(project_id, {}, error)

        if self._check_revision(project_id, self._snapshot.get('revision'), failed):
            self._request(method, {'project_id': project_id, **arguments}, received, failed)

    @Slot(str, int)
    def loadSourceDraft(self, project_id, revision):
        self._source_request('sourceDraft', project_id, {} if revision == -1 else {'revision': revision})

    @Slot(str, int, 'QVariantList')
    def saveSourceDraft(self, project_id, revision, files):
        self._source_request('saveSourceDraft', project_id, {'expected_revision': revision, 'files': files})

    @Slot(str, 'QVariantMap')
    def inspectFirmwareSource(self, project_id, arguments):
        revision = self._snapshot.get('revision')
        self._firmware_inspection = None
        params = {'project_id': project_id, 'expected_revision': revision, 'arguments': arguments}

        def failed(error):
            self.firmwareInspectionFinished.emit({}, error)

        def loaded(inspection):
            self._firmware_inspection = (params, inspection)
            self.firmwareInspectionFinished.emit(inspection, {})

        if self._check_revision(project_id, revision, failed):
            self._request('inspectFirmwareSource', params, loaded, failed)

    @Slot(QUrl)
    def exportFirmwareSource(self, url):
        if not self._firmware_inspection or not url.isLocalFile():
            self.firmwareExportFinished.emit('Inspect firmware and choose a local ZIP file.')
            return
        params, inspected = self._firmware_inspection

        def failed(error):
            self.firmwareExportFinished.emit(error['message'])

        def verified(current):
            try:
                if current != inspected:
                    raise ValueError('Firmware inputs changed. Inspect the current source before exporting.')
                manifest = {key: value for key, value in inspected.items() if key != 'files'}
                manifest['files'] = []
                buffer = BytesIO()
                with ZipFile(buffer, 'w', ZIP_DEFLATED) as archive:
                    for file in current['files']:
                        content = file['content'].encode('utf-8')
                        archive.writestr(file['path'], content)
                        manifest['files'].append({'path': file['path'], 'bytes': len(content),
                                                  'sha256': sha256(content).hexdigest()})
                    archive.writestr('paranode-source.json', json.dumps(manifest, indent=2) + '\n')
                content = buffer.getvalue()
                output = QSaveFile(url.toLocalFile())
                if not output.open(QSaveFile.OpenModeFlag.WriteOnly):
                    raise OSError(output.errorString())
                if output.write(content) != len(content) or not output.commit():
                    raise OSError(output.errorString())
            except (ValueError, OSError) as error:
                failed({'message': str(error)})
            else:
                self.firmwareExportFinished.emit('Firmware source ZIP saved.')

        if self._check_revision(params['project_id'], params['expected_revision'], failed):
            self._request('inspectFirmwareSource', params, verified, failed)

    @Slot(str)
    def loadFirmwareScaffold(self, mode):
        self._request('firmwareScaffold', {'mode': mode},
                      lambda scaffold: self.firmwareScaffoldFinished.emit(scaffold, {}),
                      lambda error: self.firmwareScaffoldFinished.emit({}, error))

    @Slot(str, int)
    def compareFirmwareRevision(self, project_id, revision):
        def failed(error):
            self.firmwareDiffFinished.emit({}, error)

        if self._check_revision(project_id, self._snapshot.get('revision'), failed):
            self._request('sourceDiff', {'project_id': project_id, 'revision': revision},
                          lambda diff: self.firmwareDiffFinished.emit(diff, {}), failed)

    @Slot()
    def cancelToolJob(self):
        if self._job.get('state') != 'running':
            return
        self._request('jobCancel', {'project_id': self._job['project_id'], 'id': self._job['id']},
                      lambda _: self._message_text('Cancellation requested.'))

    @Slot()
    def readToolCapabilities(self):
        if self._snapshot and not self._selecting:
            self._request('toolCapabilities', {'project_id': self._snapshot['id']},
                          lambda result: self._message_text(json.dumps(result, indent=2)))

    @Slot(str, float, int)
    def simulate(self, sensor, value, duration):
        self.simulateTimeline(duration, [{'at': 0, 'sensor': sensor, 'value': value}] if sensor else [])

    @Slot(int, 'QVariantList')
    def simulateTimeline(self, duration, inputs):
        self._analyze('simulate', duration=duration, inputs=inputs)

    def _workspace_position(self, group, identity, x, y, **command_options):
        workspace = dict(self._snapshot.get('workspace', {}))
        positions = dict(workspace.get(group, {}))
        positions[identity] = {'x': x, 'y': y}
        workspace[group] = positions
        self.command('SetWorkspace', {'workspace': workspace}, **command_options)

    @Slot(str, float, float)
    def position(self, studio, x, y):
        self._workspace_position('nativeQtWindows', studio, x, y)

    @Slot(str, result='QVariantMap')
    def windowLayout(self, project_id):
        key = 'projects/' + project_id.encode().hex()
        try:
            layout = json.loads(self._layout.value(key, '{}', type=str))
        except ValueError:
            return {}
        return layout if isinstance(layout, dict) else {}

    @Slot(str, 'QVariantMap')
    def saveWindowLayout(self, project_id, layout):
        if project_id != self._snapshot.get('id'):
            return
        self._layout.setValue('projects/' + project_id.encode().hex(), json.dumps(layout))
        self._layout.sync()
        if self._layout.status() != QSettings.Status.NoError:
            self._report({'code': 'workspace_io', 'message': 'Could not save the local window layout.'})

    @Slot(str, int, str, float, float)
    def componentPosition(self, project_id, revision, identity, x, y):
        def failed(error):
            self._report(error)
            self.circuitPositionFailed.emit(project_id, identity, error['message'])

        if not self._check_revision(project_id, revision, failed):
            return
        components = self._snapshot['model']['hardware']['components']
        if not any(part['id'] == identity for part in components):
            failed({'code': 'invalid_request', 'message': 'The component is no longer in the project.'})
            return
        self._workspace_position('nativeCircuitPositions', identity, x, y, project_id=project_id,
                                 revision=revision, failed=failed,
                                 saved=lambda _: self.circuitPositionSaved.emit(project_id, identity, x, y))

    @Slot()
    def close(self):
        if self._closed:
            return
        self._closed = True
        self.timer.stop()
        self._pending.clear()
        self._buffer = b''
        self.process.closeWriteChannel()
        if self.process.state() != QProcess.NotRunning and not self.process.waitForFinished(2000):
            self.process.terminate()
            if not self.process.waitForFinished(1000):
                self.process.kill()
                self.process.waitForFinished(1000)
