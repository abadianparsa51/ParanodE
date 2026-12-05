import sqlite3
import unittest
from copy import deepcopy
from engine import project_core as core
from engine.project import CATALOG,new_project

class ProjectCoreTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:');self.addCleanup(self.db.close);core.migrate(self.db)
        self.repo=core.ProjectRepository(self.db);self.id='a'*32
    def test_lossless_legacy_templates_and_visual_separation(self):
        for template in CATALOG['templates']:
            legacy=new_project(template['id']);legacy['futureField']={'preserve':[1,2]};legacy['layout']={'zoom':2}
            model=core.from_legacy(legacy)
            self.assertEqual(core.to_legacy(model,{'layout':legacy['layout']}),legacy)
            other=deepcopy(legacy);other['layout']={'zoom':3}
            self.assertEqual(core.digest(core.from_legacy(other)),core.digest(model))
    def test_revision_conflict_events_and_restore(self):
        model=core.from_legacy(new_project('proximity-led'))
        first=self.repo.commit(self.id,0,model,{},'ImportLegacy')
        second=self.repo.commit(self.id,1,model,{'zoom':2},'MoveViewport')
        self.assertEqual(first.semantic_hash,second.semantic_hash)
        self.assertFalse(self.repo.events(self.id)[-1]['semantic_changed'])
        with self.assertRaises(core.Conflict):self.repo.commit(self.id,1,model,{},'Stale')
        model['metadata']['name']='Changed'
        self.repo.commit(self.id,2,model,{},'RenameProject')
        with self.assertRaises(core.Conflict):
            self.repo.restore(self.id,2,1)
        self.assertEqual(self.repo.get(self.id).revision,3)
        restored=self.repo.restore(self.id,3,1)
        self.assertEqual(restored.revision,4);self.assertEqual(restored.model,first.model)
    def test_duplicate_component_rejected_without_writing(self):
        model=core.from_legacy(new_project('proximity-led'));model['hardware']['components']*=2
        with self.assertRaises(ValueError):self.repo.commit(self.id,0,model,{},'Invalid')
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM engineering_projects').fetchone()[0],0)

    def test_revision_history_pages_and_preserves_snapshot(self):
        model = core.from_legacy(new_project())
        original = self.repo.commit(self.id, 0, model, {}, 'ImportLegacy')
        for revision in range(1, 51):
            self.repo.commit(self.id, revision, model, {'zoom': revision}, 'MoveViewport')
        first = self.repo.revisions(self.id)
        self.assertEqual([item['revision'] for item in first['revisions']], list(range(51, 1, -1)))
        last = self.repo.revisions(self.id, first['before'])
        self.assertEqual([item['revision'] for item in last['revisions']], [1])
        self.assertIsNone(last['before'])
        self.assertEqual(self.repo.get_revision(self.id, 1), original)
        self.assertEqual(self.repo.get(self.id).revision, 51)

    def test_legacy_save_commits_core_and_rejects_stale_revision_atomically(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from engine import server
        with tempfile.TemporaryDirectory() as directory,patch.object(server,'DATA',Path(directory)):
            saved=server.save_project(new_project('proximity-led'))
            with server.database() as db:
                initial=core.ProjectRepository(db).get(saved['id'])
            updated={**saved,'name':'Renamed','expected_revision':initial.revision}
            server.save_project(updated)
            with self.assertRaises(core.Conflict):server.save_project(updated)
            with server.database() as db:
                current=core.ProjectRepository(db).get(saved['id'])
                self.assertEqual(current.revision,2)
                self.assertEqual(current.model['metadata']['name'],'Renamed')
                projection=__import__('json').loads(db.execute('SELECT document FROM projects WHERE id=?',(saved['id'],)).fetchone()[0])
                self.assertEqual(projection,core.to_legacy(current.model,current.workspace))
                self.assertNotIn('expected_revision',projection)
