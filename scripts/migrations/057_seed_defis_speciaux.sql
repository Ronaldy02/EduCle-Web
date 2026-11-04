-- Migration 057 : 13 défis spéciaux (type 's') liés aux fêtes haïtiennes
-- Transactionnelle (BEGIN/COMMIT) + idempotente (ON CONFLICT DO NOTHING)
--
-- IDs de matières — À VÉRIFIER avant exécution :
--   SELECT id, nom FROM matieres ORDER BY id;
-- Valeurs confirmées par les migrations existantes :
--   9  = Physique          10 = Chimie
--   11 = Sciences expérimentales (nommé "Biologie" dans les anciens fichiers)
--   23 = Littérature        25 = Français
--   29 = EPS                31 = EC
-- Valeurs à confirmer (TODO) :
--   TODO_HIST : matiere_id de "Histoire"
--   TODO_CG   : matiere_id de "Connaissances générales"
--
-- date_spe :
--   "MM-DD"         = exactement ce jour
--   "MM-DD/MM-DD"   = plage inclusive (ex : "09-01/09-15")
--
-- filtres JSON :
--   {"mat": N}        → quiz sur la matière N uniquement
--   {"mat": [N1,N2]}  → union de N1 et N2
--   {"mat": 0}        → toutes matières (répartition égale)
--
-- !! REMPLACE TODO_HIST ET TODO_CG PAR LES VRAIS IDs AVANT D'EXÉCUTER !!

BEGIN;

INSERT INTO defis (id, type, palier, nom, description, metrique, cible, filtres, date_spe) VALUES

-- S01 : Bataille de Vertières (18 novembre)
('S01','s',2,'Vertières',
 'Réponds correctement à 10 questions sur l''histoire d''Haïti.',
 'ans', 10, '{"mat": TODO_HIST}', '11-18'),

-- S02 : Fête de l'Indépendance (1er janvier)
('S02','s',2,'Indépendance',
 'Réponds correctement à 10 questions sur l''histoire d''Haïti.',
 'ans', 10, '{"mat": TODO_HIST}', '01-01'),

-- S03 : Jour des Aïeux (2 janvier)
('S03','s',1,'Jour des Aïeux',
 'Réponds correctement à 10 questions sur la littérature haïtienne.',
 'ans', 10, '{"mat": 23}', '01-02'),

-- S04 : Chute de la dictature Duvalier (7 février 1986)
('S04','s',2,'7 février 1986',
 'Réponds correctement à 10 questions sur la citoyenneté et l''éducation civique.',
 'ans', 10, '{"mat": 31}', '02-07'),

-- S05 : Journée internationale de la Francophonie (20 mars)
('S05','s',1,'Francophonie',
 'Réponds correctement à 10 questions en français.',
 'ans', 10, '{"mat": 25}', '03-20'),

-- S06 : Journée mondiale de l'eau (22 mars)
('S06','s',1,'Journée de l''eau',
 'Réponds correctement à 10 questions en sciences expérimentales.',
 'ans', 10, '{"mat": 11}', '03-22'),

-- S07 : Journée de la Terre (22 avril)
('S07','s',1,'Jour de la Terre',
 'Réponds correctement à 10 questions en sciences expérimentales et chimie.',
 'ans', 10, '{"mat": [11, 10]}', '04-22'),

-- S08 : Journée mondiale du livre (23 avril)
('S08','s',1,'Journée du livre',
 'Réponds correctement à 10 questions sur la littérature.',
 'ans', 10, '{"mat": 23}', '04-23'),

-- S09 : Fête du Drapeau haïtien (18 mai)
('S09','s',2,'Drapeau haïtien',
 'Réponds correctement à 10 questions sur l''histoire d''Haïti.',
 'ans', 10, '{"mat": TODO_HIST}', '05-18'),

-- S10 : Rentrée scolaire (1–15 septembre)
('S10','s',1,'Rentrée scolaire',
 'Réponds correctement à 10 questions toutes matières confondues.',
 'ans', 10, '{"mat": 0}', '09-01/09-15'),

-- S11 : Fin d'année scolaire (1–15 juin)
('S11','s',1,'Fin d''année',
 'Réponds correctement à 10 questions toutes matières confondues.',
 'ans', 10, '{"mat": 0}', '06-01/06-15'),

-- S12 : Nuit de Bois Caïman (14 août)
('S12','s',2,'Bois Caïman',
 'Réponds correctement à 10 questions sur l''histoire d''Haïti.',
 'ans', 10, '{"mat": TODO_HIST}', '08-14'),

-- S13 : Journée des Connaissances générales (2 décembre)
('S13','s',1,'Connaissances générales',
 'Réponds correctement à 10 questions de connaissances générales.',
 'ans', 10, '{"mat": TODO_CG}', '12-02')

ON CONFLICT (id) DO NOTHING;

COMMIT;
