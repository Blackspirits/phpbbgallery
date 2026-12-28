// Test the real upload widget offline. PHP integration tests cover the ZIP response.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright-core');

async function run(phpbb, gallery) {
    const template = path.join(gallery, 'core/styles/all/template');
    const footer = fs.readFileSync(path.join(template, 'event/overall_footer_after.html'), 'utf8');
    const directory = path.join(phpbb, 'phpBB/assets/javascript');
    const jquery = fs.readdirSync(directory).find(name => /^jquery-[\d.]+\.min\.js$/.test(name));
    const browser = await chromium.launch({executablePath: process.env.CHROME_BIN || '/usr/bin/google-chrome'});
    try {
        const page = await browser.newPage({offline: true, serviceWorkers: 'block'});
        await page.setContent('<form id="postform"><div id="covverall"><div class="files"></div></div></form>' +
            '<div id="outputTarget"><div class="inner"><div class="containuploads"></div></div></div>');
        await page.addScriptTag({path: path.join(directory, jquery)});
        for (const [, file] of footer.matchAll(/INCLUDEJS @phpbbgallery_core\/(js\/[^ ]+)/g)) {
            await page.addScriptTag({path: path.join(template, file)});
        }
        await page.addScriptTag({content: footer.split('<script>')[1].split('</script>')[0]});
        await page.waitForFunction(() => $('#covverall').fileupload('instance'));
        await page.evaluate(() => {
            const widget = $('#covverall').fileupload('instance');
            const target = $('.containuploads');
            const first = $('<div>').appendTo(target);
            const second = $('<div>').appendTo(target);
            const photo = name => ({name, url: '#' + name, size: 20, thumbnail: 'data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs='});
            // Two archives finish in reverse order. Each has only one initial upload row.
            widget._trigger('done', null, {context: second, result: {files: [photo('C'), photo('D')]}});
            widget._trigger('done', null, {context: first, result: {files: [{error: 'empty.jpg'}, photo('A'), photo('B')]}});
        });
        const rows = page.locator('.containuploads > .uploadImage');
        // The widget replaces each placeholder in a separate transition.
        await rows.nth(4).waitFor({timeout: 3000});
        assert.equal(await rows.count(), 5);
        assert.equal(await rows.first().locator('.error').textContent(), 'empty.jpg');
        assert.equal(await rows.locator('.preview img').count(), 4);
        assert.deepEqual(await rows.locator('.name a').evaluateAll(links => links.map(a => a.hash)), ['#A', '#B', '#C', '#D']);
        console.log('Quick upload rendered four linked photos and one error in the original ZIP order.');
        // phpBB sends an AJAX notice when the last free slot was taken after opening the form.
        await page.evaluate(() => {
            const widget = $('#covverall').fileupload('instance');
            for (const message of ['Album quota reached.<br />Please contact the administrator.',
                                   'No more than <strong>1</strong> image.']) {
                const context = $('<div>').appendTo('.containuploads');
                widget._trigger('done', null, {context, result: {MESSAGE_TEXT: message, S_USER_NOTICE: true}});
            }
        });
        await rows.nth(6).waitFor({timeout: 3000});
        assert.equal(await rows.nth(5).locator('.error').textContent(), 'Album quota reached. Please contact the administrator.');
        assert.equal(await rows.nth(6).locator('.error').textContent(), 'No more than 1 image.');
        assert.equal(await rows.locator('.name a').count(), 4);
        console.log('Album and member quota notices displayed.');
    } finally {
        await browser.close();
    }
}

run(process.argv[2], process.argv[3] || process.cwd()).catch(error => {
    console.error(error);
    process.exitCode = 1;
});
