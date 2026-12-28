<?php
// This script runs once against a private copy of the disposable board.
define('IN_PHPBB', true);
$phpbb_root_path = './';
$phpEx = 'php';
require 'common.php';

if ($db->get_sql_layer() !== 'sqlite3' || $table_prefix !== 'g_' ||
    realpath($dbhost) !== dirname(getcwd()) . '/db.sqlite') {
    throw new RuntimeException('Expected an isolated SQLite board');
}
$user->session_begin();
$auth->acl($user->data);
$user->setup();

function fixture($table, $fields)
{
    global $db;
    $db->sql_query('INSERT INTO g_gallery_' . $table . ' ' . $db->sql_build_array('INSERT', $fields));
    return (int) $db->sql_nextid();
}

function read_value($query)
{
    global $db;
    $result = $db->sql_query($query);
    $value = $db->sql_fetchfield('v');
    $db->sql_freeresult($result);
    return $value;
}

function photo($album, $status, $owner = 2, $comments = 0, $score = 0)
{
    $name = 'photo' . bin2hex(random_bytes(5));
    return fixture('images', [
        'image_name' => $name, 'image_name_clean' => $name, 'image_filename' => $name . '.jpg',
        'image_album_id' => $album, 'image_user_id' => $owner, 'image_username' => 'Member' . $owner,
        'image_comments' => $comments, 'image_time' => time(), 'image_status' => $status,
        'image_rate_avg' => $score, 'image_rate_points' => $score,
        'image_desc' => '', 'image_desc_uid' => '', 'image_desc_bitfield' => '',
    ]);
}

function album_fixture($left, $kind = 1)
{
    return fixture('albums', [
        'album_name' => 'Album' . $left, 'album_type' => $kind, 'album_user_id' => 0,
        'left_id' => $left, 'right_id' => $left + 1, 'parent_id' => 0, 'album_desc' => '', 'album_parents' => '',
    ]);
}

function observe_call($call)
{
    try {
        $result = $call();
        return is_string($result) ? $result : 'OK';
    } catch (ArgumentCountError $e) {
        return str_contains($e->getMessage(), 'moderate::delete_images') ? 'ArgumentCountError em delete_images' : 'outro ArgumentCountError';
    } catch (Error $e) {
        return str_contains($e->getMessage(), 'get_public()') ? 'Error em get_public()' : get_class($e);
    }
}

$gallery = $phpbb_container->get('phpbbgallery.core.config');
$album = $phpbb_container->get('phpbbgallery.core.album');
$cleanup = $phpbb_container->get('phpbbgallery.acpcleanup.cleanup');
$image = $phpbb_container->get('phpbbgallery.core.image');
$moderate = $phpbb_container->get('phpbbgallery.core.moderate');
$manage = $phpbb_container->get('phpbbgallery.core.album.manage');
$contest = $phpbb_container->get('phpbbgallery.core.contest');
$member = $phpbb_container->get('phpbbgallery.core.user');
$out = [];

// Control for the web import. Re-use the same service, explicitly clearing image state.
$colours = [];
foreach ([[252,0,0], [0,0,252]] as $rgb) {
    $file = dirname(getcwd()) . '/control.jpg';
    $img = imagecreatetruecolor(400, 200);
    imagefill($img, 0, 0, imagecolorallocate($img, ...$rgb));
    imagejpeg($img, $file, 100);
    $svc = $phpbb_container->get('phpbbgallery.core.file.tool');
    $svc->set_image_options(100000, 100, 100);
    $svc->set_image_data($file, '', 0, true);
    $svc->resize_image(100, 100);
    $svc->write_image($file, 90, true);
    $colours[] = sprintf('%06x', imagecolorat(imagecreatefromjpeg($file), 5, 5));
}
$out['reset'] = 'Controlo com reposição do serviço por foto, cores RGB ' . implode(', ', $colours) . '.';

$a = album_fixture(1);
$b = album_fixture(3);
$id = photo($a, 1);
$gallery->set('num_images', 1);
$moderate->delete_images([$id], [], $a);
$album->update_info($a);
$remaining = read_value("SELECT COUNT(*) AS v FROM g_gallery_images WHERE image_id=$id");
$out['moderate'] = "Eliminação via serviço e atualização do álbum. Linhas $remaining, contador global 1 → " . $gallery->get('num_images') . '.';

$id = photo($a, 1);
$gallery->set('num_images', 1);
$image->lock_images([$id], $a);
$locked = $gallery->get('num_images');
$image->approve_images([$id], $a);
$status = read_value("SELECT image_status AS v FROM g_gallery_images WHERE image_id=$id");
$out['lock'] = "Bloquear e voltar a aprovar. Estado final $status, contador 1 → $locked → " . $gallery->get('num_images') . '.';

$gallery->set('num_images', 2);
$gallery->set('num_comments', 8);
$image->handle_counter([photo($a, 1, 2, 3), photo($a, 1, 3, 5)], false);
$out['grouped'] = 'Dois autores, 3 + 5 comentários. Só handle_counter, fotos/comentários de 2/8 para '
    . $gallery->get('num_images') . '/' . $gallery->get('num_comments') . '.';

// Intercept the helper boundary only. No actual notifications leave the board.
$spy = new class {
    public $calls = [];
    public function notify($type, $data)
    {
        $this->calls[] = $data['targets'];
    }
};
$target = clone $image;
(new ReflectionProperty($target, 'notification_helper'))->setValue($target, $spy);
$seen = [];
foreach ([$a, $b] as $other) {
    $spy->calls = [];
    $target->delete_images([photo($a, 0, 2), photo($other, 0, 3)], [], false, true);
    $seen[] = json_encode($spy->calls);
}
$out['recipients'] = "Recusar fotos dos autores 2 e 3. Argumentos do notificador no mesmo álbum $seen[0], em dois $seen[1].";

$podiums = [];
foreach ([true, false] as $scored) {
    $g = album_fixture($scored ? 5 : 7, 2);
    $ct = fixture('contests', ['contest_album_id' => $g, 'contest_start' => time()-86400, 'contest_end' => 3600]);
    $approved = photo($g, 1, 2, 0, $scored ? 3 : 0);
    photo($g, 0, 2, 0, $scored ? 8 : 0);
    photo($g, 3, 2, 0, $scored ? 6 : 0);
    $contest->end($g, $ct, time()-300);
    foreach (['end', 'resync'] as $action) {
        if ($action === 'resync') {
            $contest->resync($g);
        }
        $states = [];
        foreach (['first', 'second', 'third'] as $pos) {
            $states[] = read_value("SELECT image_status AS v FROM g_gallery_images WHERE image_id=
                (SELECT contest_$pos FROM g_gallery_contests WHERE contest_id=$ct)");
        }
        $podiums[] = json_encode($states);
    }
    if ($scored) {
        $image->move_image([$approved], $b, $g);
        $album->update_info($g);
        $album->update_info($b);
        $rank = read_value("SELECT image_contest_rank AS v FROM g_gallery_images WHERE image_id=$approved");
        $dest = read_value("SELECT image_album_id AS v FROM g_gallery_images WHERE image_id=$approved");
        $stale = read_value("SELECT COUNT(*) AS v FROM g_gallery_contests WHERE contest_id=$ct
            AND $approved IN (contest_first,contest_second,contest_third)");
        $out['move'] = "Foto $approved movida para $dest (destino $b), posição $rank, referências no pódio anterior $stale.";
    }
}
$out['podium'] = "Estados no fecho e no recálculo. Com pontos $podiums[0] e $podiums[1], sem votos $podiums[2] e $podiums[3].";

$errors = [];
$errors[] = observe_call(fn() => $cleanup->delete_images([$id]));
$missingAuthor = photo($a, 1, 99999);
$errors[] = observe_call(fn() => $cleanup->delete_author_images([$missingAuthor]));
$errors[] = observe_call(fn() => $cleanup->prune(['image_album_id' => (string) $a]));
foreach ([3, 4, 5] as $owner) {
    $member->set_user_id($owner);
    $latest = $album->generate_personal_album('User' . $owner, $owner, '', $member);
}
$result = observe_call(fn() => $cleanup->delete_pegas([5], []));
$present = read_value("SELECT COUNT(*) AS v FROM g_gallery_albums WHERE album_id=$latest");
$reference = $gallery->get('newest_pega_album_id');
$profile = read_value("SELECT personal_album_id AS v FROM g_gallery_users WHERE user_id=5");
$out['newest'] = "Apagar o último de três álbuns pessoais ($latest). $result, linhas restantes $present, referência global $reference, do titular $profile.";
$member->set_user_id(6);
$withPhoto = $album->generate_personal_album('User6', 6, '', $member);
photo($withPhoto, 1, 6);
$errors[] = observe_call(fn() => $cleanup->delete_pegas([6], []));
$out['cleanup'] = 'Ficheiro em falta, autor em falta, poda e álbum pessoal com foto. ' . implode(', ', $errors) . '.';

// Pick the opposite season so that the test also exercises DST in summer.
$user->data['user_timezone'] = 'Europe/Lisbon';
$user->timezone = new DateTimeZone('Europe/Lisbon');
$nowOffset = $user->create_datetime()->getOffset();
$month = $nowOffset === 0 ? '07' : '01';
$year = (int) gmdate('Y') + 1;
$info = ['album_name' => '', 'album_desc' => '', 'album_type' => 2];
$dates = ['contest_start' => "$year-$month-12 10:00", 'contest_rating' => "$year-$month-13 10:00",
    'contest_end' => "$year-$month-14 10:00"];
$wanted = new DateTime($dates['contest_start'], $user->timezone);
$manage->update_album_data($info, $dates);
$diff = $dates['contest_start'] - $wanted->getTimestamp();
$out['dst'] = "Lisboa, desvio atual $nowOffset s, na data marcada " . $wanted->getOffset() . " s. Diferença para DateTime $diff s.";
echo json_encode($out, JSON_THROW_ON_ERROR | JSON_UNESCAPED_UNICODE);
