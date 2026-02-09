-- Manual Cleanup Script for Benchmarking Data
-- Run this in your PostgreSQL database admin tool (e.g., pgAdmin, DBeaver)

-- Step 1: Delete media_student_link records (references media table)
DELETE FROM media_student_link 
WHERE media_id IN (
    SELECT id FROM media 
    WHERE student_id IN (
        SELECT id FROM student WHERE name LIKE 'Bench Student%'
    )
);

-- Step 2: Delete all Media records for benchmarking students
DELETE FROM media 
WHERE student_id IN (
    SELECT id FROM student WHERE name LIKE 'Bench Student%'
);

-- Step 3: Delete all StudentFace records for benchmarking students
DELETE FROM student_faces 
WHERE student_id IN (
    SELECT id FROM student WHERE name LIKE 'Bench Student%'
);

-- Step 4: Delete all benchmarking Student records
DELETE FROM student 
WHERE name LIKE 'Bench Student%';

-- Verify cleanup (should return 0)
SELECT COUNT(*) as remaining_students 
FROM student 
WHERE name LIKE 'Bench Student%';
