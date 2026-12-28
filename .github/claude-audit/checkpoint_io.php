<?php
/** Inject the two Windows failure results only into the importer's namespace. */
namespace phpbbgallery\acpimport\acp;

function ftruncate($handle, $size)
{
	global $blocked;
	return $blocked ? false : \ftruncate($handle, $size);
}

function unlink($path)
{
	global $blocked;
	return $blocked ? false : \unlink($path);
}
