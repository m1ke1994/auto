export async function probeMenu(toggle, readState, initial) {
  const click = async () => {
    await toggle.click({timeout:3000});
    await toggle.page().waitForTimeout(350);
    return readState();
  };
  if (initial !== 'true' && initial !== 'false') throw Error('Mobile menu toggle has no explicit aria-expanded state');
  if (initial === 'true') await click();
  const opened = await click();
  const closed = await click();
  return {opened, closed};
}
