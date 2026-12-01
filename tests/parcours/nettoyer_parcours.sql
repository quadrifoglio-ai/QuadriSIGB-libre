-- Retire les lignes BREL laissées par les parcours et les épreuves. Le corps des tables suit l'ordre des dépendances.
CREATE TEMPORARY TABLE brel_notices AS
  SELECT DISTINCT z.notice_id AS id FROM zones z JOIN sous_zones s ON s.zone_id=z.id
  WHERE z.code='200' AND s.code='a' AND s.valeur LIKE 'BREL%';
CREATE TEMPORARY TABLE brel_usagers AS SELECT id FROM usagers WHERE nom LIKE 'BREL%' OR numero LIKE 'BREL%';
CREATE TEMPORARY TABLE brel_ex AS SELECT id FROM exemplaires WHERE notice_id IN (SELECT id FROM brel_notices) OR code_barres LIKE 'BREL%';
DELETE FROM transits WHERE exemplaire_id IN (SELECT id FROM brel_ex);
DELETE FROM reservations WHERE notice_id IN (SELECT id FROM brel_notices) OR usager_id IN (SELECT id FROM brel_usagers);
DELETE FROM prets WHERE exemplaire_id IN (SELECT id FROM brel_ex) OR usager_id IN (SELECT id FROM brel_usagers);
DELETE FROM circulation_log WHERE code_barres LIKE 'BREL%';
DELETE FROM recolement_campagnes WHERE libelle LIKE 'BREL%';
DELETE FROM exemplaires WHERE id IN (SELECT id FROM brel_ex);
DELETE FROM periodiques_abonnements WHERE notice_id IN (SELECT id FROM brel_notices);
DELETE FROM acq_notices WHERE notice_id IN (SELECT id FROM brel_notices) OR titre LIKE 'BREL%';
DELETE FROM acq_suggestions WHERE titre LIKE 'BREL%';
DELETE FROM notices WHERE id IN (SELECT id FROM brel_notices);
DELETE FROM acq_fournisseurs WHERE nom LIKE 'BREL%';
DELETE FROM poldoc_enveloppes WHERE nom LIKE 'BREL%';
DELETE FROM import_profils WHERE code LIKE 'brel%';
DELETE FROM import_rapports WHERE fichier LIKE 'BREL%';
DELETE i FROM ac_inscriptions i JOIN ac_evenements e ON e.id=i.evenement_id WHERE e.titre LIKE 'BREL%';
DELETE FROM ac_evenements WHERE titre LIKE 'BREL%';
DELETE FROM usagers WHERE id IN (SELECT id FROM brel_usagers);
DELETE FROM notification_courriers WHERE destinataire_nom LIKE 'BREL%';
DELETE FROM autorites WHERE forme_retenue LIKE 'BREL%';
DELETE FROM acq_modeles_document WHERE entete LIKE 'BREL%';
DELETE FROM fermetures_exceptionnelles WHERE motif LIKE 'BREL%';
